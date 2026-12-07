---
title: Combobox của hub-ui luôn có mũi tên, ô lọc select của HubGrid dùng chung combobox đó
type: decision
topic: goi-dung-chung
summary: Ô gõ-tìm (SearchCombobox.picker, select data-combobox) luôn hiện mũi tên ở mép phải, nút x xóa chọn nằm trước mũi tên; ô lọc select của HubGrid mặc định thành combobox này và có thể tắt bằng selectCombobox:false.
tags: [hub-ui, combobox, hubgrid, giao-dien]
status: active
trust: agreed
verified: 2026-12-08
verified_hash: da0c59c9e7a04388
covers:
  - packages/hub-ui/hub_ui/static/hub_ui/search-combobox.js::picker
  - packages/hub-ui/hub_ui/static/hub_ui/search-combobox.js::enhance
  - packages/hub-ui/hub_ui/static/hub_ui/hub-grid.js::Grid._makeCtl
---
## Ý định
Chủ dự án quyết (2026-12-07): người dùng phải nhận ra đây là combobox ngay cả khi ô còn trống.

- Bên phải ô **luôn có mũi tên xuống** (bấm là mở/đóng danh sách). Ô không bắt buộc đang có giá trị thêm
  nút **x** xóa chọn, đặt **trước** mũi tên (cùng kiểu `group_tree_select`), không thay chỗ mũi tên.
- Ô bắt buộc có giá trị vẫn chỉ có mũi tên (không được xóa về rỗng).
- Nguồn chỉ có `fetchItems` (phải gõ mới có gợi ý): mũi tên vẫn hiện nhưng chỉ đưa con trỏ vào ô.
- Ô lọc `select` của HubGrid dùng đúng control này (không dựng bản riêng). Đường lui: option
  `selectCombobox: false` / `data-select-combobox="false"` giữ `<select>` thuần; mặc định bật.

## Thực tế
`picker()` thêm nút `.sc-toggle`; `attach()` trả `{isOpen, close, toggle}` để picker điều khiển danh sách và
gắn ARIA combobox/listbox/option. HubGrid gọi `SearchCombobox.enhance` trên `<select>` của ô lọc, `<select>`
gốc ẩn nhưng giữ giá trị nên luồng `change`/`_fillSelect` không đổi.
Từ 1.3.0 combobox chạy một mình: icon SVG nhúng, tự bỏ dấu khi không có `HubFmt`, lớp riêng `.sc-input`/`.sc-dropdown`/`.sc-item` được `hub-ui.css` tạo kiểu trong `:where()`, nên app không dùng Bootstrap (vd back-office dựng bằng CSS riêng) cũng dùng được bản của gói thay vì chép riêng. App có kiểu `button` chung phải tự đặt lại nền cho `.sc-item` (kiểu `:where()` thua mọi selector của app).

Chữ gợi ý (`label`, `sub`, nhãn dòng tạo mới) luôn là văn bản thuần, không bao giờ là HTML: nó đến từ
dữ liệu người dùng nhập (từ 1.3.1).

## Chỗ lệch
- Grid chỉ enhance khi `search-combobox.js` đã nạp **trước** `hub-grid.js`; nạp sau thì lặng lẽ giữ
  `<select>` thuần, không báo lỗi.
- `data-all-value` khác `""` (vd `*`): `enhance` suy "bắt buộc" từ việc không có option rỗng nên ô chỉ có
  mũi tên, không có x; "Tất cả" thành một mục thường trong danh sách.
- Ô lọc trong header bảng hẹp mà combobox chừa 1,8-3,1 rem bên phải cho mũi tên và x, nên giá trị dài bị
  cắt nhiều hơn `<select>` cũ.
- `test_css_split.py` đóng băng CSS 0.2.0: các rule `.sc-*` cũ phải giữ nguyên, phần mới chỉ được thêm
  rule ghi đè phía sau, không sửa tại chỗ.
- Đổi giao diện mọi picker và `select[data-combobox]` của các app dùng hub-ui khi họ nâng cấp: phát hành
  như bản minor.

## Liên quan
- [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Ô lọc chữ/số của HubGrid xóa bằng nút x trong ô, phễu chỉ hiện khi có phép so sánh](quyet-dinh-hub-grid-nut-x-trong-o-loc.md)
<!-- /pbrain:refs -->
