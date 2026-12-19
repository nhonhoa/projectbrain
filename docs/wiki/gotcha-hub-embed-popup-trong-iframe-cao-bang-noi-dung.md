---
title: Iframe nhúng cao bằng nội dung nên popup position fixed nằm ở đầu iframe, ngoài màn hình
type: gotcha
topic: goi-dung-chung
summary: HubEmbed đặt iframe cao bằng nội dung nên iframe không cuộn, popup fixed bám đầu iframe và lọt khỏi màn hình khi trang cha đã cuộn xuống; từ hub-embed 0.7.0 frame báo hub-embed:modal và host tự cuộn tới popup.
tags: [hub-embed, iframe, modal, popup, postMessage]
status: active
trust: requested
verified: 2026-12-19
verified_hash: 4fa7c51723524e0f
covers:
  - packages/hub-embed/hub_embed/static/hub_embed/embed-frame.js
  - packages/hub-embed/hub_embed/static/hub_embed/embed-host.js
---
## Ý định
Trang nhúng qua `HubEmbed.mount` phải mở được popup (modal Bootstrap, `<dialog>`, lớp phủ tự viết) như khi
chạy riêng, ở mọi app nhúng, không để từng app tự vá. Yêu cầu (2026-12-19) đến từ một app nhúng gặp lỗi thật
trên điện thoại: bấm mở popup thì chỉ thấy nền mờ nháy lên, phải bấm lần hai.

## Thực tế
- Nguyên nhân: `embed-frame.js` gửi `hub-embed:resize` bằng `scrollHeight`, host đặt `iframe.style.height`
  bằng đó. Iframe không có thanh cuộn, khung nhìn của nó là cả iframe. Phần tử `position: fixed` bám khung
  nhìn ấy, tức là đầu iframe (hoặc giữa iframe nếu căn giữa), nằm ngoài màn hình khi trang cha đã cuộn xuống.
- Từ 0.7.0: `HubEmbedFrame.init()` theo dõi DOM bằng MutationObserver, gửi
  `{type: 'hub-embed:modal', open, top}` khi có phần tử khớp `modalSelector` (mặc định
  `.modal.show, [aria-modal="true"], dialog[open]`, bỏ phần tử ẩn) hoặc `body.modal-open`. `top` là khoảng từ
  đầu trang tới hộp popup (`.modal-dialog` nếu có). Popup khác dùng `HubEmbedFrame.modal(true, {top})` /
  `modal(false)`. Tắt dò: `init({modal: false})`.
- Host: khi `open` mà popup không nằm ở ba phần tư trên của màn hình thì `iframe.scrollIntoView({block:
  'start'})` rồi cuộn thêm `top`; khi đóng thì trả trang về chỗ cũ nếu người dùng chưa cuộn trong lúc mở.
  Tắt: `scrollOnModal: false`; chỉ tắt trả về: `restoreScrollOnModal: false`. Header dính ở trang cha:
  đặt `scroll-margin-top` cho iframe. Host vẫn nhận `onEvent('modal', {open, top})`.
- Cả hai phía phải từ 0.7.0: frame cũ không gửi, host cũ bỏ qua loại tin mới. App nào đang tự phát
  `hub-embed:event` kiểu "popup mở" để host cuộn thì bỏ phần đó khi đã nâng cả hai phía.

## Chỗ lệch
- Popup cuộn bên trong chính nó (nội dung dài hơn màn hình) vẫn cao theo khung nhìn của iframe, không theo
  màn hình thật; người dùng cuộn trang cha để xem phần dưới. Chưa xử lý.
- Test chạy dưới jsdom (không có bố cục): vị trí vẽ thật của popup chưa được kiểm bằng trình duyệt.

## Liên quan
- xem thêm: [hub-embed tách lõi không framework](quyet-dinh-hub-embed-loi-khong-framework.md)
- xem thêm: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
