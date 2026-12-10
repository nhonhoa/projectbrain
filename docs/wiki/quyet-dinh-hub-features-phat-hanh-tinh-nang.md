---
title: hub-features là gói riêng, hộp nhiều tính năng dùng chung; phát hành tính năng là sub-app đầu tiên
type: decision
topic: goi-dung-chung
summary: Cổng phát hành tính năng (dev, pilot, public) và chế độ dev nằm ở gói hub-features chứ không ở hub-ui, vì có model, migration và middleware; hub_features là hộp để thêm các tính năng dùng chung khác.
tags: [hub-features, phat-hanh, dev-mode, django, goi-dung-chung]
status: active
trust: agreed
covers:
  - packages/hub-features/hub_features/releases/middleware.py
  - packages/hub-features/hub_features/releases/registry.py
sources:
  - packages/hub-features/README.md
  - src/pbrain/templates/packs/dev-mode.md
verified: 2026-12-10
---
## Ý định
Nhiều dự án web cần giấu tính năng chưa xong, thử với một nhóm rồi mới mở cho mọi người, và cho
người làm bật chế độ dev để thấy mọi thứ. Mỗi dự án tự viết thì lệch nhau và lặp lại cùng lỗi, nên gom
thành một gói.

**Vì sao gói riêng, không nhét vào hub-ui.** hub-ui là lớp giao diện: không model, không migration, không
phụ thuộc vào ứng dụng chủ. Cổng phát hành có model (trạng thái, lịch sử, nhật ký dùng), migration và
middleware chặn URL; để chung gói thì dự án chỉ cần control giao diện cũng phải kéo theo bảng và
middleware.

**Vì sao `hub_features` là hộp.** Gốc gói chỉ giữ `__version__`; mỗi tính năng là một sub-package và
là một app Django riêng, thêm dần (tìm tính năng nhanh, chuẩn hóa tích hợp đăng nhập một lần...). Dự án
chỉ bật sub-app nó cần.

Quyết định thiết kế của `hub_features.releases`:
- **Ba trạng thái** `dev`, `pilot`, `public`. Tính năng mới mặc định `dev`: quên phân loại thì bị giấu,
  không bị lộ. Mọi URL phải thuộc đúng một tính năng hoặc `CORE_URLS`; lỗi cấu hình dừng khi nạp registry,
  và test `assert_all_urls_classified` bắt URL chưa phân loại.
- **Chế độ dev qua URL (`?mode=dev`), lưu session, cho mọi người dùng, nhưng không cấp quyền.** Nó chỉ
  nhấc cổng phát hành; vai trò vẫn chặn như cũ. Nhờ vậy không cần một nhóm "người làm" riêng và không
  mở đường vòng qua phân quyền.
- **Phạm vi pilot là chuỗi khóa (`SCOPE`), không phải khóa ngoại.** Gói không biết dự án gọi nó là cửa
  hàng, khách hay nhóm; dự án đưa hàm trả khóa hiện tại và danh sách lựa chọn. Pilot xét theo phạm vi của
  request hiện tại, không theo đối tượng đang xem.
- **Cổng khớp theo `view_name` có namespace**, không theo đường dẫn, để đổi tiền tố URL không làm lệch
  phân loại.
- **Trang quản lý và trang bị chặn render vào `BASE_TEMPLATE` / `CONTENT_BLOCK`** của dự án, vì Django
  không cho `{% extends %}` kèm tên block động; nên hai template của gói chỉ là phần thân.
- **Quyền quản lý mặc định là superuser**, dự án đổi bằng `CAN_MANAGE`. Đổi trạng thái bắt buộc ghi chú
  bằng chứng kiểm chứng và được ghi vào lịch sử.
- Cổng chỉ giấu giao diện và URL; job nền, signal và service vẫn chạy.

Luật cho agent khi gắn vào một dự án nằm ở gói rule `dev-mode`, không chép lại ở đây.

## Thực tế
Gói ở `packages/hub-features`, bản 0.1.0, phát hành bằng tag `hub-features-v0.1.0`; cài từ git theo tag
như các gói khác. Sub-app có: registry, middleware, tag template, trang quản lý, nhật ký dùng tính năng
chưa phát hành, helper pytest. Gói rule `dev-mode` đi kèm pbrain từ 0.19.0.

## Chỗ lệch
- Liên kết "Về trang chủ" ở trang bị chặn đang cứng là `/`, chưa lấy từ cấu hình.
- Chưa có i18n: chữ trong giao diện của gói là tiếng Việt.
- Chưa có kiểm tra tự động rằng một dự án đã bật middleware sau middleware đăng nhập; thứ tự sai thì cổng
  coi người dùng là ẩn danh và cho qua.

## Liên quan
- xem thêm: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
- xem thêm: [Gói rule dùng chung đi theo bản pbrain](quyet-dinh-goi-rule-dung-chung.md)
- xem thêm: [Đánh số phiên bản và quy trình release](quyet-dinh-phien-ban-va-release.md)
