---
title: Quan hệ cùng code: chỉ ghi vào trang khi trùng đúng hàm
type: rule
topic: wiki
summary: Trùng đúng mục covers hoặc một bên cover cả file thì ghi vào khối ref; khác hàm thì chỉ tra cứu.
tags: [ref, do-thi]
status: active
trust: agreed
covers:
  - src/pbrain/wikisync.py::_code_edges
  - src/pbrain/wikisync.py::refs_lines
  - src/pbrain/wikisync.py::MAX_SAME_CODE
verified: 2026-12-03
verified_hash: 9c681daf38deb408
---
## Ý định
Khối ref phải đủ ngắn để đọc. Thử trên một wiki thật, ghi mọi cặp trang cùng file khiến mỗi trang quanh
một file lớn nhận khoảng bảy dòng "cùng code", phần lớn không liên quan.

Vì vậy quan hệ mạnh (cùng một mục `covers`, hoặc một trang cover cả file còn trang kia cover một hàm
trong đó) mới ghi vào trang. Quan hệ yếu (khác hàm, cùng file) chỉ hiện trong `pbrain wiki related`.
Mỗi trang ghi tối đa `MAX_SAME_CODE` dòng, phần dư gom thành một dòng chỉ tới lệnh tra cứu.

## Thực tế
`src/pbrain/wikisync.py`: `_code_edges`, `refs_lines`, `MAX_SAME_CODE`.

## Chỗ lệch
Trùng `sources` không ghi vào trang, chỉ có trong tra cứu.

## Liên quan
- phụ thuộc: [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md)
