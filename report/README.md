# Báo cáo nộp bài

## Người nộp

- Họ tên và MSSV (hoặc tên nhóm): Lý Thanh Lập — 2A202603414
- Lớp (L3A / L3B): L3A
- Domain đã chọn: FAQ hội viên phòng tập FitLife (dữ liệu giả định)

## Video demo

Dài 1–2 phút, có đủ: một câu trả lời đúng, một câu ngoài phạm vi bị từ chối, một lần ngắt lời bot.
Đặt quyền *Bất kỳ ai có đường liên kết đều xem được*.

Link video: https://drive.google.com/file/d/1hMWueJK9_daZ_sjyP4e_7JdgrlDkyTDL/view?usp=sharing

## Khai báo sử dụng AI

| Công cụ | Dùng cho phần nào |
| --- | --- |
| Claude (Claude Code) | Gợi ý domain; soạn `knowledge/faq.md`, `eval/questions.json`; viết `scripts/measure_latency.py`; chạy script đo (gọi API OpenAI thật) và đọc log/transcript để điền `ARCHITECTURE.md`, `docs/EVALUATION.md` |
| — | Mọi số liệu đều đo thật: bằng giọng của tôi qua trình duyệt (log `voice-agent run`) và bằng giọng tổng hợp chạy qua pipeline của bot (`docs/tuning/*.json`); không có số nào do AI tự đặt ra. Video demo do tôi tự quay |
