---
title: Nút và popup gọi máy chủ phải hiện trạng thái chờ, dùng HubBusy của hub-ui
type: decision
topic: goi-dung-chung
summary: Nút bấm và nút xác nhận của popup đang chờ máy chủ hiện spinner, aria-busy và không bấm lặp được, qua HubBusy (hub-ui 2.2.0); form submit chỉ bật khi trang khai data-hub-busy-submit.
tags: [hub-ui, loading, nut-bam, popup, giao-dien]
status: active
trust: requested
verified: 2026-12-15
verified_hash: ccc7745467235d2a
covers:
  - packages/hub-ui/hub_ui/static/hub_ui/hub-ui.js::HubBusy
  - packages/hub-ui/hub_ui/static/hub_ui/ui-dialog.js
  - packages/hub-ui/tests/test_busy_js.py
---
## Ý định
Chủ dự án yêu cầu (2026-12-14): nút bấm phải cho người dùng biết đang chờ xử lý, không im lặng chờ (vd nút
chia sẻ). Áp cho cả nút bấm và popup, và làm trong gói dùng chung để mọi app có cùng hành vi.

- **Mở rộng cái đã có, không viết bản thứ hai.** Trước đó chỉ nút Xem của thanh lọc (`HubFilterBar.busy`) và
  vùng bảng (`HubTable.loading`, `.hub-loading`) có trạng thái chờ. `HubBusy` là lõi chung; thanh lọc gọi qua
  nó, vùng dùng lại lớp phủ `.hub-loading.is-loading`.
- **Dấu hiệu:** `data-hub-busy` (cho JS và automation), `aria-busy`, `.is-loading`; nút bị disabled (thẻ
  `<a>` thì `aria-disabled` và nuốt click). Spinner vẽ bằng CSS của gói, không cần Bootstrap hay Tabler.
- **Popup:** `UIDialog.confirm/prompt` nhận `action`: dialog không đóng ngay khi bấm xác nhận mà chờ máy chủ,
  lỗi thì đóng và ném lỗi cho nơi gọi. Nút xóa `[data-hub-delete]` dùng cách này.
- **Form submit không bật mặc định.** Submit tải file hay mở tab mới không đổi trang, nên nút sẽ quay mãi.
  Trang tự khai `data-hub-busy-submit`, kèm số mili giây tự tắt cho các submit đó. Nút bật sau một tick để
  trình duyệt còn gửi `name=value` của nút, không bật khi submit bị chặn, và tắt khi quay lại bằng bfcache.

## Thực tế
`hub-ui.js` (`HubBusy`, `HubFilterBar.busy`, `HubApi.deleteItem`), `ui-dialog.js` (`action`,
`UIDialog.actions`), `hub-ui.css` (`.hub-busy-btn.is-loading`, từ 2.4.0 ẩn cả icon Font Awesome đầu nút; `UIDialog` nằm ở file tĩnh `ui-dialog.js`, `ui_dialog.html` chỉ nạp nó, để app Jinja dùng được); test `tests/test_busy_js.py` +
`run_busy.js` (jsdom); trang trưng bày `#sc-busy`.

## Chỗ lệch
- CSS của gói chỉ được chọn theo class `.hub-*` (`test_css_split.py` của bản đã phát hành), nên spinner gắn
  vào class `.hub-busy-btn` chứ không vào thuộc tính `data-hub-busy`.
- `<input type=submit>` không có `::before`: chỉ bị disabled và đổi con trỏ, không có spinner.
- App tự chép `ui_dialog.html` bản cũ thì không có `action`. `deleteItem` nhận ra qua `UIDialog.actions` và
  quay về cách cũ (hỏi rồi mới gọi); code trang tự viết phải tự kiểm.
- Chưa có cách tự bật cho mọi nút gọi `fetch`: trang phải bọc lời gọi bằng `HubBusy.during`.

## Liên quan
- xem thêm: [Trạng thái chờ của iframe](quyet-dinh-hub-ui-trang-thai-cho-cua-iframe.md)
- phụ thuộc: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
