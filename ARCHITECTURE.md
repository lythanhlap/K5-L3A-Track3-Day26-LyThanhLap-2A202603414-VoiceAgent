# Voice Agent Architecture Record

Team cập nhật tài liệu này cùng source. Ghi quyết định kiểm chứng được (số liệu, file, lệnh),
không ghi API key. `voice-agent submission-check` fail nếu còn chữ `TODO`.

## 1. System overview

Luồng một lượt hỏi đáp: âm thanh từ micro trình duyệt đi qua WebRTC (SmallWebRTC, trang
`localhost:7860/client`) vào pipeline Pipecat. Silero VAD xác định người dùng đã ngừng nói,
STT chuyển âm thanh thành chữ, LLM đọc câu hỏi và gọi tool `search_knowledge` để tra
`knowledge/faq.md`, sau đó trả lời ngắn gọn; TTS đọc câu trả lời và phát lại qua WebRTC.
Mỗi lượt user/bot được ghi vào `logs/transcript-<session>.jsonl`.

```text
Mic ─► WebRTC ─► VAD ─► STT ─► LLM ◄──► search_knowledge (knowledge/faq.md)
                                │
Loa ◄── WebRTC ◄──────── TTS ◄──┘          LLM ──► logs/transcript-*.jsonl
```

- **Domain:** FAQ hội viên phòng tập **FitLife** (dữ liệu giả định, dùng cho bài lab).
- **Người dùng mục tiêu:** hội viên và khách đang tìm hiểu phòng tập, hỏi nhanh qua giọng nói.
- **Phạm vi trả lời:** giờ mở cửa, ngày lễ, giá gói tập, đăng ký, tập thử, ưu đãi sinh viên,
  huấn luyện viên cá nhân, lớp nhóm, bảo lưu, chuyển nhượng, hoàn tiền, quên thẻ, tủ đồ,
  gửi xe, đồ cần mang, quy định trẻ em, hotline (18 mục). Mọi câu ngoài các chủ đề này
  (thời tiết, giá vàng, tư vấn dinh dưỡng, tin tức…) agent từ chối.

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | OpenAI `gpt-4o-transcribe` | `STT_PROVIDER=openai` | Nhận dạng tiếng Việt tốt, chỉ cần một key OpenAI |
| LLM | OpenAI `gpt-4.1-mini` | `LLM_TEMPERATURE=0.3`, `LLM_MAX_TOKENS=150` | Model nhỏ, token đầu nhanh, hỗ trợ function calling; nhiệt độ thấp để bám tài liệu; 150 token đủ cho câu trả lời ≤ 3 câu (mục 4, cấu hình 3) |
| TTS | OpenAI `gpt-realtime-2.1-mini`, giọng `marin` | `TTS_SPEED=1.0`, `TTS_INSTRUCTIONS` đọc tiếng Việt | Giữ mặc định: TTFB TTS đo được chỉ 0,4–0,9 s, không phải nút thắt latency |
| VAD / turn-taking | Silero VAD + smart-turn của Pipecat | `VAD_STOP_SECS=0.6`, `VAD_CONFIDENCE=0.7`, `ALLOW_INTERRUPTIONS=true` | 0,2 s cắt câu tại chỗ ngập ngừng (mục 4); 0,6 s hết cắt lời, latency tương đương 1,0 s |
| Knowledge base | 18 mục, `knowledge/faq.md` (FAQ phòng tập giả định) | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | `voice-agent eval` đạt 100% (22/22); ngưỡng 0.2 vẫn loại được 4/4 câu ngoài phạm vi |

## 3. Grounding và an toàn

- System prompt (`src/voice_agent/prompts.py`) bắt buộc: trả lời bằng tiếng Việt, tối đa 3 câu
  ngắn, không markdown/emoji/bảng vì câu trả lời được đọc thành tiếng; **mọi câu hỏi kiến thức
  phải gọi `search_knowledge` trước** và chỉ dùng thông tin tool trả về.
- Tool `search_knowledge` (`src/voice_agent/tools.py`) tìm từ khoá có IDF, bỏ dấu tiếng Việt,
  trả về tối đa `KB_TOP_K` mục có điểm ≥ `KB_MIN_SCORE`. Không đạt ngưỡng → `found=false`.
- Khi `found=false`, bot nói "Xin lỗi, mình chưa có thông tin này trong tài liệu." rồi gợi ý
  hỏi chủ đề khác. Câu chào/cảm ơn/tạm biệt trả lời tự nhiên, không gọi tool.
- Tránh bịa: `LLM_TEMPERATURE=0.3`, persona không chứa kiến thức (kiến thức chỉ nằm trong
  `knowledge/faq.md`), heading KB viết theo cách người dùng hay nói để retrieval tìm đúng.
- Log: transcript chỉ ghi văn bản các lượt hội thoại vào `logs/` (đã nằm trong `.gitignore`),
  không ghi âm thanh, không ghi API key. Chỉ trích đoạn đã lọc thông tin cá nhân vào
  `docs/EVALUATION.md`.

## 4. Thí nghiệm tuning

Mỗi cấu hình hỏi cùng 5 câu, mỗi câu có một chỗ ngập ngừng 0,5 s ở giữa: (1) "Mấy giờ…
phòng gym mở cửa?", (2) "Giá thuê PT… một buổi?", (3) "Lớp yoga… học mấy giờ?", (4) "Mình quên
mang… thẻ hội viên rồi.", (5) "Giá vàng… hôm nay bao nhiêu?" (ngoài phạm vi).

**Cách đo (đo thật bằng API, không bấm giờ tay).** Vì micro thu nhiều tiếng ồn (xem phần đo
bằng giọng thật bên dưới), các cấu hình được đo bằng `scripts/measure_latency.py`: câu hỏi
được tổng hợp bằng OpenAI TTS (`gpt-4o-mini-tts`, giọng `alloy`, khác giọng bot), bỏ khoảng lặng
đầu/cuối, chèn 0,5 s ngập ngừng, rồi đẩy vào **đúng pipeline của bot** (STT → user aggregator có
Silero VAD + smart-turn → LLM + `search_knowledge` → TTS) theo nhịp thời gian thực 20 ms/khung.

- *Latency* = thời điểm khung âm thanh bot đầu tiên − thời điểm khung tiếng nói cuối của câu
  hỏi (không gồm độ trễ mạng WebRTC tới trình duyệt).
- *Cắt lời* = VAD coi chỗ ngập ngừng là hết lượt, câu hỏi bị tách thành ≥ 2 lượt.
- *Đúng* = câu trả lời cuối có thông tin đúng tài liệu (giờ "5 giờ 30", "300 nghìn", "6 giờ",
  "số điện thoại/khuôn mặt") hoặc từ chối đúng với câu 5.
- Mỗi cấu hình chạy **3 lần × 5 câu = 15 lượt**. Số liệu thô: `docs/tuning/cfg*.json`.

| # | Thay đổi so với baseline | Latency TB (s) | Số lần bị cắt lời | Đúng / tổng | Nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| 0 | Baseline (`.env.example`, `VAD_STOP_SECS=0.2`) | 4,46 | 2 / 15 | 5 / 15 | Câu bị tách ("Lớp yoga" / "Học mấy giờ?"), đoạn ngắn dễ bị STT nhận sai |
| 1 | `VAD_STOP_SECS=0.6` | 4,91 | 0 / 15 | 7 / 15 | Hết cắt lời; 2 lượt STT trả chuỗi rỗng làm lệch ngữ cảnh lượt sau |
| 2 | `VAD_STOP_SECS=1.0` | 4,88 | 0 / 15 | 7 / 15 | Không tốt hơn 0,6 s; chờ lâu hơn mà không tăng độ đúng |
| 3 | `VAD_STOP_SECS=0.6` + `LLM_MAX_TOKENS=150` | 4,39* | 1 / 15 | 8 / 15 | Câu trả lời ngắn hơn; *bỏ 1 lượt ngoại lai 25,4 s (STT rỗng, chờ hết timeout) |

Đo thêm bằng **giọng thật** qua trình duyệt (log `voice-agent run`, 1 lần × 5 câu, cùng 5 câu):

| Cấu hình | Latency TB (s) | Bị cắt lời | Đúng / tổng | Quan sát |
| --- | ---: | ---: | ---: | --- |
| `VAD_STOP_SECS=0.2` | 4,71 | 4 / 5 | 2 / 5 | 4 câu bị tách tại chỗ ngập ngừng, đoạn ngắn bị STT nhận thành tiếng nước ngoài |
| `VAD_STOP_SECS=0.6` | 3,81 (4 câu) | 0 / 5 | 1 / 5 | Hết tách câu, nhưng mic ồn → STT vẫn nhận sai 3/5 câu |

Phân rã thời gian (TTFB trong log): STT 0,8–2,2 s (STT dạng batch, chỉ chạy sau khi hết lượt),
LLM 0,7–1,4 s **× 2 lần** (lần 1 chọn tool, lần 2 sinh câu trả lời), TTS 0,4–0,9 s.

**Kết luận cấu hình chốt: #3 — `VAD_STOP_SECS=0.6`, `LLM_MAX_TOKENS=150`.**
- `VAD_STOP_SECS` là tham số quyết định chất lượng: 0,2 s cắt câu ở chỗ ngập ngừng (2/15 bằng
  giọng máy, 4/5 bằng giọng thật), đoạn ngắn bị cắt ra thì STT nhận sai và bot hỏi lại. 0,6 s
  loại gần hết cắt lời; 1,0 s không cải thiện thêm mà người dùng phải chờ lâu hơn.
- Chênh lệch latency giữa các cấu hình (≈ 0,5 s) nhỏ hơn dao động giữa các lượt đo
  (2,3–7,2 s, chủ yếu do thời gian gọi API), nên không cấu hình nào nhanh hơn rõ rệt. Trade-off chấp nhận: thêm 0,4 s chờ VAD
  để không bị cắt lời.
- Nút thắt latency thật là STT batch + hai lần gọi LLM, không phải VAD. Hướng cải thiện tiếp:
  STT streaming (`STT_PROVIDER=deepgram`).
- Lỗi grounding phát hiện: câu (4) "mình quên mang thẻ hội viên" — LLM **không gọi tool ở cả
  12/12 lượt** mà tự trả lời (bịa "báo lễ tân kiểm tra thông tin"), vì coi đây là câu tâm sự
  chứ không phải câu hỏi. Cần sửa prompt (xem `docs/EVALUATION.md`).

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Có — "giá vàng hôm nay": `found=false`, bot nói "chưa có thông tin này trong tài liệu" và gợi ý hỏi về phòng tập (mục 4) |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn | Có — khi STT ra chữ nước ngoài, bot hỏi "Bạn vui lòng nói rõ hơn…", không bịa (mục 4) |
| Người dùng ngắt lời | Bot dừng phát ngay (`ALLOW_INTERRUPTIONS=true`), nghe câu mới và trả lời câu mới | Có — phiên giọng thật `aaa0f529`: khi mic có tiếng lúc bot đang nói, bot dừng, transcript ghi `"interrupted": true`; ngắt lời chủ động được quay trong video demo (`report/README.md`). Script không kiểm tra được vì không có loa phát thời gian thực |
| Provider lỗi 401/429/timeout | `voice-agent check --online` báo lỗi key trước khi chạy; khi chạy, lỗi hiện trong log terminal, người dùng kết nối lại | Có — key sai: `check --online` in "key bị từ chối (HTTP 401)", exit code 1. Khi STT trả rỗng/timeout giữa phiên (1 lượt đo tuning), bot chờ rồi hỏi lại, không treo phiên. 429 chưa gặp |
| Người dùng im lặng lâu | Bot giữ im lặng chờ, không tự nói (chưa làm bài nâng cao D) | Có — `scripts/measure_latency.py bargein --bargein` đẩy 12 s im lặng sau câu trả lời: không có lượt mới nào (`docs/tuning/bargein.json`) |

## 6. Reproducibility

- Python 3.13.5, `pipecat-ai` 1.18.0, `openai` 3.67.0, Windows 11, trình duyệt Google Chrome (trình duyệt mặc định của máy). Âm thanh: máy có kết nối tai nghe Bluetooth
  thinkplus LP5 và mic tích hợp Realtek; transcript không ghi trình duyệt đã dùng mic nào. Mic Bluetooth ở chế độ
  Hands-Free chỉ thu âm băng hẹp, có thể là một nguyên nhân khiến STT nhận sai khi hỏi bằng giọng thật.
- Model: STT `gpt-4o-transcribe`, LLM `gpt-4.1-mini`, TTS `gpt-realtime-2.1-mini`.
- Lệnh: `python -m pip install -e ".[dev]"`, `voice-agent check --online`, `voice-agent run`,
  mở `http://localhost:7860/client`.
- Đo tuning: `$env:VAD_STOP_SECS="0.6"; $env:LLM_MAX_TOKENS="150"; python scripts/measure_latency.py cfg3`
  (cần `OPENAI_API_KEY`, tốn ít credit). Đo ngày 12/12/2026.
- Mạng khi đo latency: Wi-Fi (card MediaTek Wi-Fi 6 MT7921, liên kết 1,2 Gbps); server chạy local,
  STT/LLM/TTS gọi API OpenAI qua Internet.
