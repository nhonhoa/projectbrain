---
title: Khi nào wiki được coi là đã chuyển sang index sinh tự động
type: rule
topic: wiki
summary: Index có dấu pbrain:index hoặc pbrain.toml khai chủ đề; còn lại thì sync không đụng.
tags: [migrate]
status: active
trust: agreed
covers:
  - src/pbrain/wikisync.py::is_managed
  - src/pbrain/wikisync.py::sync
  - src/pbrain/wikisync.py::_migrate
verified: 2026-12-03
verified_hash: 5c5aeb7c1901764c
---
## Ý định
Nâng pbrain không được tự ý đổi wiki viết tay của dự án đang dùng. Chỉ khi chủ dự án chạy
`pbrain wiki sync --migrate`, hoặc khai `[wiki.topics]`, thì tool mới quản index.

Khai chủ đề được tính là đã chuyển để một lần ghi đè nhầm `index.md` (mất dấu) được sinh lại, thay vì
wiki âm thầm quay về chế độ viết tay. Trước khi thay một index viết tay, tóm tắt trong đó được chép
vào các trang còn trống.

## Thực tế
`src/pbrain/wikisync.py`: `is_managed`, `sync`, `_migrate`. Wiki chưa chuyển vẫn bị lint theo kiểu cũ
(lỗi `ORPHAN`), và hook đầu phiên gợi ý lệnh migrate.

## Chỗ lệch
Tiêu đề nhóm của index cũ thường là loại trang chứ không phải chủ đề, nên sau migrate cần người rà lại
`[wiki.topics]`.

## Liên quan
- phụ thuộc: [Index sinh từ front matter, chủ đề khai trước](quyet-dinh-index-sinh-tu-front-matter.md)

<!-- pbrain:refs -->
- cùng code: [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md) (`src/pbrain/wikisync.py::sync`)
<!-- /pbrain:refs -->
