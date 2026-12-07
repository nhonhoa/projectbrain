---
title: Drift đo theo nội dung code, không theo ngày commit
type: rule
topic: wiki
summary: Trang chỉ bị báo lệch khi đúng định nghĩa nó cover thay đổi so với lúc xác nhận.
tags: [drift]
status: active
trust: agreed
covers:
  - src/pbrain/wiki.py::drift
  - src/pbrain/wiki.py::page_drift
  - src/pbrain/wiki.py::covers_hash
verified: 2026-12-07
verified_hash: 4699626d7143022d
---
## Ý định
Cảnh báo drift phải đáng tin: sửa hàm khác trong cùng file không được làm trang bị báo. Vì vậy
`covers` nên trỏ tới hàm, lớp hoặc hằng (`file.py::ten`), chỉ trỏ cả file khi trang nói về cả file
hoặc file không phải Python.

Mốc so sánh là commit cuối tính đến hết ngày `verified`. `pbrain wiki confirm` còn lưu dấu vân tay
`verified_hash`, nên xác nhận vẫn đúng khi code chưa commit.

## Thực tế
`src/pbrain/wiki.py`: `drift`, `page_drift`, `covers_hash`, `confirm`.

## Chỗ lệch
File không phải Python chỉ được so cả file; `::ten` trên đó chỉ kiểm tra tên có xuất hiện.

## Liên quan
- xem thêm: [Hook luôn fail-open](quy-tac-hook-fail-open.md)
