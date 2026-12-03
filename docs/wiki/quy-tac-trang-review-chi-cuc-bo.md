---
title: Trang review chỉ chạy cục bộ và không bao giờ push
type: rule
topic: review
summary: Máy chủ review kiểm Host, Origin, token cho mọi thao tác ghi; chỉ commit thư mục wiki.
tags: [bao-mat]
status: active
trust: agreed
covers:
  - src/pbrain/review.py::commit
  - src/pbrain/review.py::ReviewHandler.do_POST
sources:
  - docs/review-service.md
verified: 2026-12-03
verified_hash: 42a869ec4b07b95b
---
## Ý định
Trang review ghi file và chạy git trên máy người dùng, nên một trang web khác trong trình duyệt không
được gọi vào nó: kiểm `Host` mọi request; với mọi thao tác ghi, kiểm `Origin` (khi trình duyệt gửi)
và token sinh theo lần chạy. Nút commit chỉ commit thư mục wiki dù đang stage thứ khác, và không push.

## Thực tế
`src/pbrain/review.py`: `commit`, `ReviewHandler.do_POST`.

## Chỗ lệch
Địa chỉ bind mặc định là 127.0.0.1 nhưng `pbrain serve --host` cho phép đổi; trang không có đăng nhập,
nên không nên mở ra mạng.

## Liên quan
- xem thêm: [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md)
