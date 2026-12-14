---
title: Trạng thái chờ của iframe xử lý một lần trong hub-ui, bằng ảnh nền
type: decision
topic: goi-dung-chung
summary: Iframe tải chậm hiện "Đang tải…" nhờ HubFrame của hub-ui tự áp cho mọi iframe, bằng ảnh nền của chính iframe, không bọc hay phủ lớp lên nó.
tags: [hub-ui, iframe, loading, giao-dien]
status: active
trust: agreed
verified: 2026-12-14
verified_hash: 692bd2458e53004c
covers:
  - packages/hub-ui/hub_ui/static/hub_ui/hub-ui.js
  - packages/hub-ui/tests/test_frame_js.py
---
## Ý định
Iframe tải chậm chỉ là một ô trắng, người dùng không biết đang chờ hay đã lỗi. Chủ dự án duyệt thiết kế:

- Xử lý **một lần trong hub-ui**, tự áp cho mọi iframe kể cả chèn sau, không khai gì ở từng trang. Trang nào
  nhúng iframe cũng gặp cùng vấn đề; làm riêng từng trang thì trang mới dễ bị sót.
- Dùng **ảnh nền của iframe**, không bọc và không phủ lớp. Di chuyển iframe vào khung bọc làm nó tải lại, mà
  URL mở ứng dụng có thể chỉ dùng được một lần. Lớp phủ thì phải bám vị trí và kích thước theo bố cục của
  từng trang.
- Chỉ cần JS: trang có thể không nạp `hub-ui.css` hay Bootstrap.
- Tắt bằng `data-hub-frame="off"`.

## Thực tế
Module `HubFrame` trong `hub-ui.js`; ca kiểm ở `tests/test_frame_js.py`; giới hạn ghi ở README của gói, mục
"HubFrame". Gói không tự tạo iframe phụ nào.

## Chỗ lệch
- jsdom không tải tài liệu trong iframe nên test tự phát sự kiện `load`; hình vẽ và chuyển động của spinner
  chỉ kiểm được bằng trình duyệt thật.

## Liên quan
- xem thêm: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Nút và popup gọi máy chủ phải hiện trạng thái chờ, dùng HubBusy của hub-ui](quyet-dinh-hub-ui-trang-thai-cho-cua-nut.md) (xem thêm)
<!-- /pbrain:refs -->
