---
title: Wiki của pbrain viết tiếng Việt
type: decision
topic: nguyen-tac
summary: Người dùng và người đóng góp ban đầu là người Việt, nên trang wiki viết tiếng Việt.
tags: [ngon-ngu]
status: active
trust: agreed
sources:
  - pbrain.toml
verified: 2026-12-03
---
## Ý định
Chủ dự án chốt ngày 03/12/2026: wiki của repo này viết tiếng Việt, vì đối tượng dùng và đóng góp ban đầu
là người Việt. Quyết định này chỉ áp cho wiki của repo. Mã nguồn, docstring, README và template phát
cho dự án khác vẫn bằng tiếng Anh (suy ra: chủ dự án chưa yêu cầu đổi).

Repo công khai: trang wiki không được nêu dự án, dữ liệu hay hệ thống riêng của ai.

## Thực tế
`pbrain.toml`: `lang = "vi"` và `sections` tiếng Việt. Tên file trang là ASCII không dấu.

## Chỗ lệch
`SCHEMA.md` và khối quy tắc trong `CLAUDE.md` do `pbrain init` sinh ra, hiện chỉ có bản tiếng Anh.

## Liên quan
- xem thêm: [Index sinh từ front matter, chủ đề khai trước](quyet-dinh-index-sinh-tu-front-matter.md)
