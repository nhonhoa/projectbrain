---
title: Index sinh từ front matter, chủ đề khai trước
type: decision
topic: wiki
summary: index.md sinh toàn bộ theo chủ đề rồi loại trang; chủ đề phải khai trong pbrain.toml.
tags: [index, chu-de]
status: active
trust: agreed
covers:
  - src/pbrain/wikisync.py::render_index
  - src/pbrain/wikisync.py::page_problems
  - src/pbrain/wikisync.py::TYPE_ORDER
verified: 2026-12-03
verified_hash: e17ce67cc8c1304f
---
## Ý định
Agent và người đọc đi ba tầng: danh sách chủ đề ngắn, rồi một chủ đề (nhóm theo loại trang), rồi trang
chi tiết. Trang đã thay thế hoặc ngừng dùng nằm riêng ở cuối để không bị lấy nhầm.

Mỗi trang khai đúng một `topic` và một câu `summary`; `tags` dùng cho từ khoá cắt ngang nhiều chủ đề.
Chủ đề phải khai trước trong `[wiki.topics]`, vì để tự do thì sẽ sinh các chủ đề gần trùng nhau và
việc tìm theo chủ đề mất tác dụng.

Thứ tự loại trang: khái niệm, quy tắc, quyết định, hợp đồng, tính năng, gotcha.

## Thực tế
`src/pbrain/wikisync.py`: `render_index`, `page_problems`, `TYPE_ORDER`. Lint báo lỗi khi thiếu
`topic`/`summary` hoặc index lệch: `src/pbrain/wiki.py::lint_wiki`.

## Chỗ lệch
Danh sách chủ đề trong index không có link nhảy tới mục, vì trang review dùng `#` cho điều hướng riêng.
Chưa tách index theo chủ đề; một file là đủ ở quy mô vài chục trang.

## Liên quan
- phụ thuộc: [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md)
- xem thêm: [Khi nào wiki được coi là đã chuyển sang index sinh tự động](quy-tac-wiki-da-chuyen-doi.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Front matter chỉ là một phần nhỏ của YAML](gotcha-front-matter-khong-phai-yaml.md) (xem thêm)
- được trỏ tới bởi: [Wiki của pbrain viết tiếng Việt](quyet-dinh-wiki-viet-tieng-viet.md) (xem thêm)
<!-- /pbrain:refs -->
