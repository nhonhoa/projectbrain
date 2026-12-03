---
title: Tool chỉ ghi phần dẫn xuất, không ghi tri thức
type: decision
topic: nguyen-tac
summary: Tool được sinh index và khối ref; nội dung tri thức do người và agent viết.
tags: [index, ref]
status: active
trust: agreed
covers:
  - src/pbrain/wikisync.py::sync
  - src/pbrain/wikisync.py::apply_refs
sources:
  - README.md
verified: 2026-12-03
verified_hash: ec5ee887d63c0eae
---
## Ý định
Tri thức là markdown trong git do người và agent viết. Tool đọc, tìm và kiểm tra nó. Thứ duy nhất tool
được ghi là phần tính lại được từ tri thức: `index.md` và khối nằm giữa hai dòng đánh dấu `pbrain:refs`.

Lý do: index và quan hệ giữa các trang phải luôn đúng mà không dựa vào việc agent nhớ cập nhật tay,
còn nội dung thì không được để máy đoán. Gợi ý "trang này nhắc trang kia mà chưa link" chỉ được in ra,
không tự chèn.

Khối ref là dữ liệu dẫn xuất nên được ghi cả vào trang quyết định; phần chữ của quyết định vẫn không sửa.

## Thực tế
`src/pbrain/wikisync.py`: `sync`, `apply_refs`, `render_index`. Phần ngoài hai dòng đánh dấu giữ nguyên,
kể cả kiểu xuống dòng. Nguyên tắc số 2 trong mục "Design rules" của `README.md`.

## Chỗ lệch
`pbrain wiki sync --migrate` ghi thêm `topic` và `summary` vào front matter (chép từ index viết tay),
và khai chủ đề vào `pbrain.toml`. Đây là bước chuyển đổi, chỉ điền trường còn trống.

## Liên quan
- xem thêm: [Index sinh từ front matter, chủ đề khai trước](quyet-dinh-index-sinh-tu-front-matter.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md) (phụ thuộc)
- được trỏ tới bởi: [Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn](quy-tac-khong-goi-llm-khong-phu-thuoc.md) (xem thêm)
- được trỏ tới bởi: [Quan hệ cùng code: chỉ ghi vào trang khi trùng đúng hàm](quy-tac-khoi-ref-cung-code.md) (phụ thuộc)
- cùng code: [Khi nào wiki được coi là đã chuyển sang index sinh tự động](quy-tac-wiki-da-chuyen-doi.md) (`src/pbrain/wikisync.py::sync`)
<!-- /pbrain:refs -->
