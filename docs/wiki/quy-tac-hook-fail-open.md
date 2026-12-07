---
title: Hook luôn fail-open
type: rule
topic: hooks
summary: Lỗi bất kỳ trong hook thì thoát 0 và không chặn; với agy phải in câu trả lời cho đi tiếp, vì im lặng bị coi là từ chối.
tags: [hook]
status: active
trust: agreed
covers:
  - src/pbrain/hooks.py::_run
  - src/pbrain/templates/pbrain_run.py
verified: 2026-12-07
verified_hash: ae83cd46e6e8b638
---
## Ý định
Máy thiếu pbrain, thiếu git hoặc config sai không được làm người dùng kẹt. Mọi lỗi kết thúc bằng mã 0.
Chỉ chặn khi có phát hiện cụ thể: viết lại component đã có trong catalog (trước khi sửa), trang wiki
thiếu `topic`/`summary` (sau khi sửa), và trang drift hoặc chưa xếp được vào index (khi agent báo xong,
mỗi trang một lần mỗi phiên).

Với agy, "im lặng" không phải fail-open: agy coi hook trước tool không có `decision` là từ chối lệnh
ghi. Vì vậy, khi pbrain lỗi hoặc không tìm thấy, hook của agy vẫn phải in câu trả lời cho đi tiếp:
`{"decision": "allow"}` trước tool, `{}` ở các sự kiện khác.

## Thực tế
`src/pbrain/hooks.py::_run` trả lời agy như trên khi handler ném lỗi. Runner
`src/pbrain/templates/pbrain_run.py` thoát 0 khi không tìm được pbrain (thứ tự tìm: `PBRAIN_PYTHON`,
venv của dự án, `python` đang chạy runner, lệnh `pbrain` trên PATH). Runner cũng tự in câu trả lời
cho agy khi pbrain không in gì. Codex tiếp tục khi nhận mã 0 và không có phản hồi.
Lệnh khởi chạy của Codex trả mã 0 cả khi runner không chạy được hoặc pbrain cũ
chưa nhận `hook codex`.

## Chỗ lệch
Pre-commit không phải hook agent: `pbrain check` trả mã 1 khi có ERROR và chặn commit (có chủ ý).

Runner không cứu được trường hợp lệnh hook không chạy được. Ví dụ: không có `python` trên PATH,
hoặc cwd sai khiến không tìm thấy file runner. Khi đó agy vẫn từ chối lệnh ghi.
`pbrain init --hooks` cảnh báo hai trường hợp này. Chi tiết ở
[Hook của agy](gotcha-hook-agy-sau-tool.md).

## Liên quan
- thực thi bởi: [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Behavior case cần Python của dự án, pbrain trên PATH không đủ](gotcha-case-can-python-cua-du-an.md) (xem thêm)
- được trỏ tới bởi: [Chia việc giữa wiki và agentmemory, báo qua hook khi máy có agentmemory](quyet-dinh-chia-viec-voi-agentmemory.md) (phụ thuộc)
- được trỏ tới bởi: [Drift đo theo nội dung code, không theo ngày commit](quy-tac-drift-theo-noi-dung.md) (xem thêm)
<!-- /pbrain:refs -->
