---
title: Hook luôn fail-open
type: rule
topic: hooks
summary: Lỗi bất kỳ trong hook thì thoát 0 và im lặng; hook hỏng không bao giờ chặn việc thật.
tags: [hook]
status: active
trust: agreed
covers:
  - src/pbrain/hooks.py::_run
  - src/pbrain/templates/pbrain_run.py
verified: 2026-12-03
verified_hash: 532cf33368817659
---
## Ý định
Máy thiếu pbrain, thiếu git hoặc config sai không được làm người dùng kẹt. Mọi lỗi kết thúc bằng mã 0.
Chỉ chặn khi có phát hiện cụ thể: viết lại component đã có trong catalog (trước khi sửa), trang wiki
thiếu `topic`/`summary` (sau khi sửa), và trang drift hoặc chưa xếp được vào index (khi agent báo xong,
mỗi trang một lần mỗi phiên).

## Thực tế
`src/pbrain/hooks.py::_run`; runner `src/pbrain/templates/pbrain_run.py` thoát 0 khi không interpreter
nào import được pbrain.

## Chỗ lệch
Pre-commit không phải hook agent: `pbrain check` trả mã 1 khi có ERROR và chặn commit (có chủ ý).

## Liên quan
- thực thi bởi: [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Drift đo theo nội dung code, không theo ngày commit](quy-tac-drift-theo-noi-dung.md) (xem thêm)
- được trỏ tới bởi: [Hook sau tool của agy chưa báo lại cho agent](gotcha-hook-agy-sau-tool.md) (xem thêm)
<!-- /pbrain:refs -->
