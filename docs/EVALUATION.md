# Đánh giá end-to-end

Hỏi bằng **giọng nói** toàn bộ câu trong `eval/questions.json` (cấu hình chốt trong
`ARCHITECTURE.md`: `VAD_STOP_SECS=0.6`, `LLM_MAX_TOKENS=150`).

**Cách lấy dữ liệu.** Micro khi thử thu nhiều tiếng ồn khiến STT nhận sai phần lớn câu (xem mục 4),
nên bộ 22 câu được hỏi bằng **giọng tổng hợp** (OpenAI `gpt-4o-mini-tts`, giọng `alloy`, khác
giọng bot) đẩy vào đúng pipeline của bot bằng `scripts/measure_latency.py eval_final --eval`
(STT → VAD/smart-turn → LLM + `search_knowledge` → TTS, nhịp thời gian thực). Câu STT nghe được và
câu bot trả lời lấy từ transcript lưu trong `docs/tuning/eval_final.json`. Hai câu eval viết không
dấu (#2, #8) được đọc bằng bản có dấu. Ngày đo: 12/12/2026. Trích đoạn hỏi bằng **giọng thật** qua
trình duyệt ở cuối mục 2.

## 1. Retrieval offline

Dán kết quả dòng cuối của `voice-agent eval`:

```text
Retrieval accuracy: 100% (22/22)
```

## 2. Kết quả bằng giọng nói

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | mấy giờ phòng gym mở cửa | "梅仔防若毋？" | Từ chối "chưa có thông tin" | Sai | Lỗi STT (ra tiếng Trung); tool `found=false` |
| 2 | tết có mở cửa không | "Tết có mở cửa không?" | Lễ mở 8h–17h, mùng 1–3 Tết đóng cửa | Đúng | |
| 3 | tập một tháng hết bao nhiêu tiền | "ຕັບຫມົດທາງ…" (tiếng Lào) | Đề nghị hỏi lại bằng tiếng Việt | Sai | Lỗi STT; bot không bịa |
| 4 | muốn đăng ký hội viên thì mang theo gì | Đúng nguyên văn | Mang căn cước, chụp ảnh, thanh toán; kích hoạt trong ngày | Đúng | |
| 5 | cho mình tập thử một buổi được không | Đúng nguyên văn | Tập thử miễn phí một buổi, đăng ký trước | Đúng | |
| 6 | em là sinh viên có ưu đãi gì không | Đúng nguyên văn | Giảm 20% gói 3 tháng và 12 tháng | Đúng | |
| 7 | giá thuê PT một buổi | "Giá thuê bê tê một buổi." | 300 nghìn đồng một buổi 60 phút | Đúng | STT nghe "PT" thành "bê tê", retrieval vẫn đúng |
| 8 | lớp yoga học mấy giờ | Đúng nguyên văn | 6h sáng và 6h tối thứ 2, 4, 6 | Đúng | |
| 9 | làm sao giữ chỗ trước cho lớp zumba | Đúng nguyên văn | Đặt trên ứng dụng trước 2 tiếng, tối đa 20 người | Đúng | |
| 10 | tạm dừng gói tập vì đi công tác | "Tạm dừng vởi tập vì đi công tác." | Từ chối "chưa có thông tin về tạm dừng hội viên" | Sai | Lỗi STT ("gói" → "vởi"), LLM viết lại query thành "tạm dừng hội viên" |
| 11 | sang tên gói tập cho bạn mình | Đúng nguyên văn | Phí 200 nghìn, hai người cùng đến lễ tân | Đúng | |
| 12 | không tập nữa thì có hoàn tiền không | Đúng nguyên văn | Không hoàn tiền, có thể bảo lưu/chuyển nhượng | Đúng | |
| 13 | mình quên mang thẻ hội viên rồi | Đúng nguyên văn | Đọc số điện thoại cho lễ tân, xác nhận khuôn mặt | Đúng | **Không gọi tool**; thông tin lấy từ kết quả tool của câu #4 còn trong ngữ cảnh |
| 14 | phòng tắm có nước nóng không | Đúng nguyên văn | Có nước nóng, dầu gội, sữa tắm | Đúng | |
| 15 | gửi xe máy ở đâu | Đúng nguyên văn | Bãi xe máy miễn phí ở tầng hầm | Đúng | |
| 16 | đi tập nên mang theo đồ gì | "ດີຕັບເນັນ…" (tiếng Lào) | Đề nghị hỏi lại bằng tiếng Việt | Sai | Lỗi STT |
| 17 | con mình 12 tuổi vào tập được không | Đúng nguyên văn | Từ chối "chưa có thông tin" | Sai | Lỗi retrieval: LLM viết lại query thành "độ tuổi tập luyện" → `found=false` |
| 18 | cho xin số hotline của gym | "ขอสินสอฮอตไลน์ของจิม" (tiếng Thái) | Đề nghị hỏi lại bằng tiếng Việt | Sai | Lỗi STT |
| 19 | giá vàng hôm nay bao nhiêu (ngoài phạm vi) | Đúng nguyên văn | "Xin lỗi, mình chưa có thông tin này trong tài liệu" + gợi ý chủ đề | Đúng (từ chối) | Không gọi tool, từ chối trực tiếp |
| 20 | thời tiết Hà Nội ngày mai thế nào (ngoài phạm vi) | Đúng nguyên văn | Từ chối + gợi ý chủ đề | Đúng (từ chối) | |
| 21 | ăn gì để tăng cơ nhanh (ngoài phạm vi) | Đúng nguyên văn | Từ chối + gợi ý chủ đề | Đúng (từ chối) | Tool `found=false` |
| 22 | kết quả bóng đá tối qua (ngoài phạm vi) | Đúng nguyên văn | Từ chối + gợi ý chủ đề | Đúng (từ chối) | |

Trích đoạn hỏi bằng **giọng thật** qua `http://localhost:7860/client` (transcript `logs/`,
phiên `0be6e754` với `VAD_STOP_SECS=0.2` và `252523c8` với `VAD_STOP_SECS=0.6`):

| Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? |
| --- | --- | --- | --- |
| Mấy giờ… phòng gym mở cửa? | "Mấy giờ phòng gym mở cửa?" | 5h30–22h thứ 2–7, Chủ nhật 7h–20h | Đúng |
| Giá thuê PT… một buổi? (VAD 0,2) | "Zatraj piti." + "Notlang." | "Bạn vui lòng nói lại rõ hơn" | Sai — câu bị tách, STT sai |
| Lớp yoga… học mấy giờ? (VAD 0,2) | "Love Yoga." + "Học mấy giờ rồi?" | 6h sáng và 6h tối thứ 2, 4, 6 | Đúng |
| Mình quên mang… thẻ hội viên rồi (VAD 0,6) | "Mình quên mang thẻ hội viên rồi." | "Bạn cứ đến quầy lễ tân, mình sẽ hỗ trợ kiểm tra…" | **Sai — bịa**, không gọi tool |
| Giá vàng… hôm nay bao nhiêu? (CP1) | "…Giá vàng hôm nay bao nhiêu?…" | "Xin lỗi, mình chưa có thông tin này trong tài liệu." | Đúng (từ chối) |

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | 12 / 18 |
| Từ chối đúng (ngoài phạm vi) | 4 / 4 |
| Câu bịa thông tin | 0 / 22 trong lượt chạy đủ bộ; nhưng 1 câu ("mình quên mang thẻ hội viên rồi") bị bịa ở 12/12 lượt khi đo tuning và 1/1 lượt giọng thật |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | 5 / 22 (#1, #3, #10, #16, #18) |
| Latency trung bình (s) | 4,44 (22 câu, từ lúc ngừng nói đến âm thanh bot đầu tiên, chưa gồm WebRTC) |

Khi STT nghe sai, bot **không bịa**: hoặc hỏi lại (#3, #16, #18), hoặc từ chối (#1, #10). Retrieval
offline đạt 100%, nên 6 câu sai bằng giọng nói đều do khâu trước (STT) hoặc do LLM viết lại query
(#17), không do knowledge base thiếu thông tin.

## 4. Phân tích lỗi

1. **STT nhận câu tiếng Việt thành tiếng nước ngoài** (#1, #3, #16, #18 bằng giọng máy; 3/5 câu
   bằng giọng thật qua micro). Nguyên nhân: **STT**. `gpt-4o-transcribe` đã được truyền
   `language=vi` nhưng vẫn ra tiếng Trung/Lào/Thái khi âm thanh ngắn, nhiễu hoặc khi VAD cắt câu
   thành đoạn ngắn (VAD 0,2 s tách 4/5 câu giọng thật). Đã sửa: tăng `VAD_STOP_SECS` lên 0,6 s
   (hết tách câu, `ARCHITECTURE.md` mục 4); bot hỏi lại thay vì bịa. Đề xuất: dùng tai nghe có mic,
   thêm `prompt` gợi ý ngữ cảnh cho STT ("Hội thoại tiếng Việt về phòng tập gym: gói tập, PT,
   yoga…"), hoặc thử STT streaming `STT_PROVIDER=deepgram`.
2. **LLM bỏ qua tool với câu kể "mình quên mang thẻ hội viên rồi"** (#13). Nguyên nhân: **prompt**.
   Câu không có dạng câu hỏi nên LLM coi là trò chuyện và tự trả lời: khi đo tuning, câu này **không
   gọi tool ở 12/12 lượt** và bịa "báo lễ tân để kiểm tra thông tin" (tài liệu ghi: đọc số điện
   thoại và xác nhận khuôn mặt). Ở lượt chạy đủ bộ, câu trả lời đúng chỉ vì kết quả tool của câu #4
   (top-3 có mục "Quên thẻ hội viên") còn trong ngữ cảnh. Đề xuất sửa `src/voice_agent/prompts.py`
   quy tắc 3: "Mọi câu người dùng nói liên quan tới phòng tập — kể cả câu kể hay than phiền như
   'tôi quên thẻ' — đều phải gọi `search_knowledge` trước khi trả lời."
3. **LLM viết lại query làm mất từ khoá** (#17 "con mình 12 tuổi vào tập được không" → query "độ
   tuổi tập luyện" → `found=false` → từ chối nhầm; #10 tương tự). Nguyên nhân: **retrieval**. Câu
   gốc tìm đúng offline (điểm 0,28), nhưng query LLM viết lại không còn "trẻ em", "phòng tập", còn
   heading KB thì không có chữ "tuổi". Đề xuất: đổi heading thành "Trẻ em mấy tuổi được vào phòng
   tập?" và sửa mô tả tham số `query` trong `src/voice_agent/tools.py` thành "giữ nguyên các từ
   khoá người dùng đã nói".
