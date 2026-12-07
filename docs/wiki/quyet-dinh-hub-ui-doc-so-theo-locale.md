---
title: hub-ui đọc số theo locale dự án khai, không khai thì không đụng vào ô nhập
type: decision
topic: goi-dung-chung
summary: Từ hub-ui 2.0.0, quy tắc đọc số (Python và JS giống nhau) chỉ bật khi dự án khai locale; không khai thì ô data-hub-number là ô chữ thường; không bao giờ lấy locale của trình duyệt hay hệ điều hành.
tags: [hub-ui, so, locale, hubnumber, parse-number]
status: active
trust: requested
verified: 2026-12-08
verified_hash: a73dc69799335596
covers:
  - packages/hub-ui/hub_ui/formatting.py
  - packages/hub-ui/tests/number_parse_cases.json
---
## Ý định
Chủ dự án quyết (2026-12-08), vì số điền sẵn kiểu Việt `12.345` từng bị server đọc thành 12,345:

- Cùng một chữ cho cùng một số trên mọi máy: locale là khai báo của dự án, không lấy từ trình duyệt hay
  hệ điều hành.
- Ở `vi-VN`, gõ `32.5` hiểu là 32,5: dấu chấm chỉ là hàng nghìn khi đủ nhóm ba chữ số.
- Người dùng phải thấy ngay giá trị được hiểu khi gõ xong; server chỉ kiểm tra lại.
- Dự án không khai locale thì hub-ui không đụng vào ô nhập: gõ gì gửi nấy. Quyết định này thay đề xuất
  ban đầu "mặc định vi-VN"; chủ dự án chọn nó sau khi được nêu rõ app đang dùng `data-hub-number` phải
  khai locale khi nâng lên 2.0.0.

## Thực tế
- Khai bằng setting `HUB_NUMBER_LOCALE` và `<html data-hub-locale>` (`{% hub_locale_attr %}`). Cách dùng ở
  README của gói.
- Không khai: `parse_number`, `format_number`, `hub_number`, `HubNumber.get/set` dùng số kiểu máy
  (`1234.5`); `HubFmt` định dạng và đọc, `HubTable`, `HubGrid` giữ y như 1.3.1.
- `en-US` là đối xứng của `vi-VN`, nên `32,5` ở đó là 32.5.
- Ba chỗ khai locale (Python, `hub-ui.js`, `hub-grid.js` vì file này chạy độc lập); test so cả ba.

## Chỗ lệch
- Quy tắc chặt (không bỏ ký tự lạ) chỉ áp cho `parse_number`, `HubFmt.parseNumber` và ô `data-hub-number`.
  Chữ trong ô bảng và ô lọc của `HubGrid` / `HubTable` vẫn đọc nới (`5k5` thành 55) để đọc được đơn vị.
- Sửa một số đã có phân cách đổi nghĩa theo đúng quy tắc: xóa chữ số cuối của `1.250` còn `1.25` là 1,25.
  Ô viết lại `1,25` khi rời ô nên nhìn thấy được, nhưng không bị chặn. Chưa hỏi chủ dự án có muốn bỏ
  phân cách khi ô được focus hay không.
- Giá trị server điền sẵn không được viết lại lúc tải trang, chỉ bị đánh dấu nếu sai dạng.

## Liên quan
- xem thêm: [Quy trình thêm hoặc sửa control dùng chung](quy-trinh-them-sua-control-dung-chung.md)
