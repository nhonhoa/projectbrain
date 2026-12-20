---
title: Ô lọc chữ/số của HubGrid xóa bằng nút x trong ô, phễu chỉ hiện khi có phép so sánh
type: decision
topic: goi-dung-chung
summary: Ô lọc text/number của HubGrid có nút x ở mép phải trong ô để xóa lọc cột đó; nút phễu chỉ hiện khi menu có phép so sánh để chọn, không còn phễu chỉ chứa mỗi "Xóa lọc".
tags: [hub-ui, hubgrid, bo-loc, giao-dien]
status: active
trust: agreed
verified: 2026-12-08
verified_hash: d4c185138ba79c56
covers:
  - packages/hub-ui/hub_ui/static/hub_ui/hub-grid.js::Grid._makeCtl
---
## Ý định
Chủ dự án hỏi (2026-12-07): sao xóa lọc một ô chữ không đơn giản là nút x trong ô, mà phải bấm biểu
tượng phễu cạnh ô rồi chọn "Xóa lọc"? Ở chế độ server, cột không khai `data-param-op` thì menu phễu chỉ
có đúng một mục "Xóa lọc", nên phễu là thừa. Chủ dự án duyệt sửa trong gói dùng chung, không vá riêng app.

- Ô lọc text/number có nút **x** trong ô, ở mép phải, chỉ hiện khi ô có chữ; bấm là xóa lọc cột đó. Cùng
  cách với nút x của combobox ([quyết định combobox](quyet-dinh-hub-ui-combobox-mui-ten-va-select-cua-grid.md)).
- Phễu chỉ hiện khi có phép so sánh để chọn: chế độ client, hoặc cột server có `data-param-op`. Khi đó x
  nằm trong ô, bên trái phễu.
- Đường lui: `clearButton: false` / `data-clear-button="false"` giữ control của 1.1. Phát hành như bản minor
  (1.2.0), cùng cách với 1.1.0 (đổi giao diện, có tùy chọn tắt).

## Thực tế
Phễu bị ẩn bằng thuộc tính `hidden`, vẫn nằm trong DOM ngay sau ô nhập: test của bản đã phát hành tìm phễu
bằng `input.nextSibling`, nên nút x được đặt sau phễu và định vị tuyệt đối.

## Chỗ lệch
- Chưa có.

## Liên quan
- xem thêm: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Chọn dòng trong bảng có hai phạm vi, visible và filter, dùng HubSelect của hub-ui](quyet-dinh-hub-ui-chon-dong-hai-pham-vi.md) (xem thêm)
<!-- /pbrain:refs -->
