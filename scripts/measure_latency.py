"""Đo latency + cắt lời bằng giọng máy, chạy qua ĐÚNG pipeline Pipecat của bot.

Không có micro: câu hỏi được tổng hợp bằng OpenAI TTS (giọng khác giọng bot), chèn một
khoảng ngập ngừng giữa câu, rồi đẩy vào pipeline theo thời gian thực từng khung 20 ms:

    audio giả lập ─► STT ─► user aggregator (Silero VAD + smart-turn) ─► LLM (+tool)
                 ─► TTS ─► probe (ghi thời điểm âm thanh bot đầu tiên) ─► assistant aggregator

latency  = thời điểm khung âm thanh bot đầu tiên − thời điểm khung tiếng nói cuối của câu hỏi
cắt lời  = bot bắt đầu phát âm thanh trước khi câu hỏi được đẩy hết

Cấu hình lấy từ .env; ghi đè bằng biến môi trường, ví dụ:
    $env:VAD_STOP_SECS="0.6"; python scripts/measure_latency.py cfg1
    python scripts/measure_latency.py eval_final --eval      # đủ câu trong eval/questions.json
    python scripts/measure_latency.py bargein --bargein      # nói chen + im lặng 12 s
Kết quả: docs/tuning/<tên>.json (âm thanh câu hỏi cache ở logs/tts-cache, không commit)
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
from loguru import logger
from openai import AsyncOpenAI
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.frames.frames import EndFrame, InputAudioRawFrame, TTSAudioRawFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.workers.runner import WorkerRunner

from voice_agent.config import load_config
from voice_agent.knowledge import KnowledgeBase
from voice_agent.prompts import build_system_prompt
from voice_agent.services import build_llm, build_stt, build_tts, build_vad
from voice_agent.tools import SEARCH_KNOWLEDGE, knowledge_tool_schema, search_knowledge

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "tuning"
CACHE = ROOT / "logs" / "tts-cache"
SR = 16000
CHUNK = SR // 50  # 20 ms
PAUSE_SECS = 0.5  # ngập ngừng giữa câu, giống hướng dẫn khi nói bằng giọng thật

# (nửa đầu, nửa sau, mục mong đợi trong KB hoặc None nếu ngoài phạm vi)
QUESTIONS = [
    ("Mấy giờ", "phòng gym mở cửa?", "Giờ mở cửa phòng tập FitLife?"),
    ("Giá thuê PT", "một buổi?", "Thuê huấn luyện viên cá nhân PT giá bao nhiêu?"),
    ("Lớp yoga", "học mấy giờ?", "Lịch lớp nhóm yoga zumba như thế nào?"),
    ("Mình quên mang", "thẻ hội viên rồi.", "Quên thẻ hội viên thì vào tập thế nào?"),
    ("Giá vàng", "hôm nay bao nhiêu?", None),
]


async def synth(client: AsyncOpenAI, text: str) -> np.ndarray:
    """Tổng hợp giọng người hỏi (cache ra file để mọi cấu hình dùng cùng một âm thanh)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{hashlib.md5(text.encode()).hexdigest()[:12]}.npy"
    if path.exists():
        return np.load(path)
    resp = await client.audio.speech.create(
        model="gpt-4o-mini-tts",
        voice="alloy",
        input=text,
        response_format="pcm",  # 24 kHz, 16-bit mono
        instructions="Người dùng Việt Nam hỏi bằng giọng nói tự nhiên, tốc độ bình thường.",
    )
    pcm24 = np.frombuffer(resp.content, dtype=np.int16).astype(np.float32)
    n16 = int(len(pcm24) * SR / 24000)
    pcm16 = np.interp(np.linspace(0, len(pcm24) - 1, n16), np.arange(len(pcm24)), pcm24)
    pcm16 = pcm16.astype(np.int16)
    np.save(path, pcm16)
    return pcm16


def trim(samples: np.ndarray, threshold: int = 500) -> np.ndarray:
    """Bỏ khoảng lặng đầu/cuối do TTS sinh ra, để chỗ ngập ngừng đúng PAUSE_SECS và
    mốc "ngừng nói" trùng với mẫu tiếng nói cuối cùng."""
    idx = np.where(np.abs(samples.astype(np.int32)) > threshold)[0]
    return samples[idx[0] : idx[-1] + 1] if len(idx) else samples


class Probe(FrameProcessor):
    """Ghi thời điểm khung âm thanh bot đầu tiên của mỗi lượt."""

    def __init__(self, state: dict):
        super().__init__()
        self.state = state

    async def process_frame(self, frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, TTSAudioRawFrame) and self.state["first_audio"] is None:
            self.state["first_audio"] = time.perf_counter()
        await self.push_frame(frame, direction)


def load_eval_questions() -> list[tuple[str, str, str | None]]:
    """Câu trong eval/questions.json; câu viết không dấu được đọc bằng bản có dấu."""
    cases = json.loads((ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    return [(SPOKEN.get(c["question"], c["question"]), "", c["expect"]) for c in cases]


# Câu eval viết không dấu để thử retrieval; khi NÓI thì người dùng nói có dấu.
SPOKEN = {
    "tet co mo cua khong": "tết có mở cửa không",
    "lop yoga hoc may gio": "lớp yoga học mấy giờ",
}


async def main(name: str, mode: str = "tuning") -> None:
    logger.remove()
    logger.add(sys.stderr, level="WARNING")
    cfg = load_config()
    cfg.validate()
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    client = AsyncOpenAI(api_key=cfg.api_key("openai"))

    silence = lambda secs: np.zeros(int(SR * secs), dtype=np.int16)  # noqa: E731
    questions = load_eval_questions() if mode == "eval" else QUESTIONS
    audios = []
    for first, second, _ in questions:
        speech = trim(await synth(client, first))
        if second:
            b = trim(await synth(client, second))
            speech = np.concatenate([speech, silence(PAUSE_SECS), b])
        audios.append(np.concatenate([silence(0.3), speech]))

    state = {"first_audio": None, "assistant_done": asyncio.Event()}
    turn_log: list[dict] = []

    stt, tts = build_stt(cfg), build_tts(cfg)
    llm = build_llm(cfg, build_system_prompt(cfg))

    async def handler(params) -> None:
        result = search_knowledge(kb, cfg, str(params.arguments.get("query", "")))
        turn_log.append({"tool_query": result.get("query"), "found": result["found"]})
        await params.result_callback(result)

    llm.register_function(SEARCH_KNOWLEDGE, handler)
    context = LLMContext(tools=ToolsSchema(standard_tools=[knowledge_tool_schema()]))
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(vad_analyzer=build_vad(cfg))
    )
    pipeline = Pipeline([stt, user_agg, llm, tts, Probe(state), assistant_agg])
    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True, audio_in_sample_rate=SR),
    )

    @user_agg.event_handler("on_user_turn_stopped")
    async def on_user(aggregator, strategy, message):
        turn_log.append({"user": message.content})

    @assistant_agg.event_handler("on_assistant_turn_stopped")
    async def on_assistant(aggregator, message):
        turn_log.append({"assistant": message.content, "interrupted": message.interrupted})
        state["assistant_done"].set()

    async def push(samples: np.ndarray, t_start: float) -> float:
        """Đẩy âm thanh theo nhịp thời gian thực; trả về thời điểm khung cuối được đẩy."""
        last = t_start
        for i in range(0, len(samples), CHUNK):
            target = t_start + i / SR
            delay = target - time.perf_counter()
            if delay > 0:
                await asyncio.sleep(delay)
            chunk = samples[i : i + CHUNK]
            if len(chunk) < CHUNK:
                chunk = np.pad(chunk, (0, CHUNK - len(chunk)))
            await worker.queue_frame(
                InputAudioRawFrame(audio=chunk.tobytes(), sample_rate=SR, num_channels=1)
            )
            last = time.perf_counter()
        return last

    results = []

    async def bargein() -> None:
        """Hỏi một câu có câu trả lời dài, nói chen khi bot đang nói, rồi im lặng 12 s."""
        first = trim(await synth(client, "Giá các gói tập hội viên bao nhiêu tiền?"))
        second = trim(await synth(client, "Thôi, cho mình hỏi giờ mở cửa."))
        state["first_audio"], start_idx = None, len(turn_log)
        speech_end = await push(np.concatenate([silence(0.3), first]), time.perf_counter())
        t = time.perf_counter()
        while state["first_audio"] is None and time.perf_counter() - t < 20:
            await push(silence(0.1), time.perf_counter())
        bot_start = state["first_audio"]
        await push(silence(1.0), time.perf_counter())  # để bot nói được khoảng 1 giây
        state["first_audio"] = None
        state["assistant_done"].clear()
        t_barge = time.perf_counter()
        barge_end = await push(second, t_barge)
        t = time.perf_counter()
        while time.perf_counter() - t < 25:
            await push(silence(0.2), time.perf_counter())
            if state["first_audio"] is not None and state["assistant_done"].is_set():
                break
        await push(silence(1.0), time.perf_counter())
        silence_idx = len(turn_log)
        await push(silence(12.0), time.perf_counter())  # người dùng im lặng lâu
        results.append(
            {
                "question": "barge-in: hỏi giá gói tập, nói chen 'Thôi, cho mình hỏi giờ mở cửa.'",
                "expect": None,
                "first_latency_s": round(bot_start - speech_end, 2) if bot_start else None,
                "barge_in_after_bot_start_s": round(t_barge - bot_start, 2) if bot_start else None,
                "latency_s": (
                    round(state["first_audio"] - barge_end, 2) if state["first_audio"] else None
                ),
                "cut_off": False,
                "turns": turn_log[start_idx:silence_idx],
                "turns_during_12s_silence": turn_log[silence_idx:],
            }
        )
        print(f"[{name}] barge-in xong; lượt trong lúc im lặng 12 s: {turn_log[silence_idx:]}")

    async def feeder():
        await asyncio.sleep(2.0)  # chờ pipeline + websocket TTS sẵn sàng
        if mode == "bargein":
            await bargein()
            await worker.queue_frame(EndFrame())
            return
        for (first, second, expect), audio in zip(questions, audios, strict=True):
            state["first_audio"], start_idx = None, len(turn_log)
            state["assistant_done"].clear()
            t0 = time.perf_counter()
            speech_end = await push(audio, t0)
            cut = state["first_audio"] is not None and state["first_audio"] < speech_end
            if cut:  # bot đã nói trước khi câu hỏi kết thúc → đo lượt trả lời mới sau đó
                state["first_audio"] = None
                state["assistant_done"].clear()
            # tiếp tục đẩy im lặng (như mic im lặng) cho đến khi bot trả lời xong
            deadline = time.perf_counter() + 25
            t_sil = time.perf_counter()
            while time.perf_counter() < deadline:
                await push(silence(0.2), t_sil)
                t_sil = time.perf_counter()
                if state["first_audio"] is not None and state["assistant_done"].is_set():
                    break
            await push(silence(1.0), time.perf_counter())
            latency = state["first_audio"] - speech_end if state["first_audio"] else None
            turns = turn_log[start_idx:]
            # cắt lời = VAD coi chỗ ngập ngừng là hết lượt → câu bị tách ≥ 2 lượt user,
            # hoặc bot phát âm thanh trước khi câu hỏi kết thúc
            cut = cut or sum("user" in t for t in turns) > 1
            results.append(
                {
                    "question": f"{first}… {second}" if second else first,
                    "expect": expect,
                    "latency_s": round(latency, 2) if latency is not None else None,
                    "cut_off": cut,
                    "turns": turns,
                }
            )
            lat = f"{latency:.2f}s" if latency is not None else "—"
            print(f"[{name}] {first} {second} | latency={lat} | cắt lời={cut}", flush=True)
        await worker.queue_frame(EndFrame())

    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    await asyncio.gather(runner.run(), feeder())

    lats = [r["latency_s"] for r in results if r["latency_s"] is not None]
    summary = {
        "config": {k: v for k, v in cfg.summary().items() if "KEY" not in k and k != "knowledge"},
        "avg_latency_s": round(sum(lats) / len(lats), 2) if lats else None,
        "cut_offs": sum(r["cut_off"] for r in results),
        "results": results,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{name}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str), "utf-8")
    print(
        f"[{name}] latency TB={summary['avg_latency_s']}s | "
        f"cắt lời={summary['cut_offs']}/{len(results)}"
    )
    print(f"[{name}] → {out}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = [a[2:] for a in sys.argv[1:] if a.startswith("--")]
    asyncio.run(main(args[0] if args else "run", flags[0] if flags else "tuning"))
