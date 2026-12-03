---
title: Front matter chỉ là một phần nhỏ của YAML
type: gotcha
topic: wiki
summary: Chỉ hỗ trợ key: value và danh sách gạch đầu dòng; dấu thăng đứng sau khoảng trắng bị coi là chú thích.
tags: [front-matter]
status: active
trust: inferred
covers:
  - src/pbrain/wiki.py::parse_front_matter
  - src/pbrain/wikisync.py::_tags
verified: 2026-12-03
verified_hash: e597f5ce74f330d9
---
## Ý định
Không phụ thuộc thư viện YAML, nên bộ đọc chỉ hiểu `key: value` và danh sách `- mục`.

Bẫy khi viết trang:
- Phần sau ` #` (khoảng trắng rồi `#`) bị cắt, kể cả trong `title` hay `summary`.
- Không có map lồng nhau, không có chuỗi nhiều dòng.
- Dấu nháy chỉ được bỏ khi bao trọn cả giá trị.
- `tags: [a, b]` được đọc là chuỗi rồi tách ở `wikisync`, không phải danh sách YAML thật.

## Thực tế
`src/pbrain/wiki.py::parse_front_matter`, `src/pbrain/wikisync.py::_tags`.

## Chỗ lệch
Trang không phải UTF-8 làm `lint_page` văng lỗi, trong khi `wikisync` chỉ bỏ qua trang đó.

## Liên quan
- xem thêm: [Index sinh từ front matter, chủ đề khai trước](quyet-dinh-index-sinh-tu-front-matter.md)
