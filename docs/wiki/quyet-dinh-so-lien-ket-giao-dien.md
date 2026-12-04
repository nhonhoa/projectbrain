---
title: Bản đồ liên kết giữa các hệ thống ở mức dự án, khai tay trong repo tri thức chung
type: decision
topic: goi-dung-chung
summary: Để thấy bức tranh chung hệ thống nào dùng hệ thống nào, mỗi liên kết là một dòng trong links.toml của repo tri thức chung; pbrain map in bản đồ và sinh trang web tương tác; không theo dõi tới từng file.
tags: [links, ban-do, ecosystem, consumers]
status: active
trust: agreed
verified: 2026-12-04
verified_hash: 0e34f4aa76adbe93
covers:
  - src/pbrain/linkmap.py::load
  - src/pbrain/linkmap.py::add_packages
  - src/pbrain/linkmap.py::session_line
---
## Ý định
Chủ dự án muốn nhìn được các hệ thống dùng nhau ra sao: qua API HTTP, SSO chung, hàng đợi, gói,
iframe nhúng. Mục tiêu là **bức tranh chung**, không phải chi tiết từng chỗ dùng.

Đã chốt (2026-12-04):

- **Mức dự án, không mức file.** Mỗi liên kết là một dòng: từ hệ thống nào, tới hệ thống nào, qua cái
  gì. Phương án trước (trang contract có `covers`, nhận bên dùng qua biến môi trường và cổng, cảnh báo
  khi code giao diện đổi) bị bỏ vì phức tạp và chưa cần.
- **Khai tay trong `links.toml` của repo tri thức chung** (repo khai ở `extends`, riêng tư), không ở
  repo nguồn có thể công khai và không chỉ ở `~/.pbrain` của máy: có git, chuyển máy vẫn dùng được.
  Tên các hệ thống là thông tin riêng nên chỉ nằm ở đó.
- **Liên kết qua gói Python không khai tay**: lấy từ `pbrain consumers`, vốn đã quét được.
- **Xem bằng trang web tương tác** (`pbrain map --html`, và trang `/map` của `pbrain serve`), một file
  HTML tự chứa, không tải gì từ mạng.
- **Agent biết phạm vi ảnh hưởng ngay đầu phiên**: hook session-start in một dòng "dùng ... / được dùng
  bởi ..." của dự án hiện tại, chỉ đọc `links.toml`, không quét.

## Thực tế
`src/pbrain/linkmap.py`, lệnh `pbrain map [HỆ THỐNG] [--json] [--packages] [--html FILE]`. Bản
`links.toml` đầu tiên soạn từ một lần khảo sát các dự án trên máy (biến môi trường, URL, cổng của trình
chạy app); từ đó trở đi sửa tay khi thêm hoặc bỏ liên kết.

- `hide = true` trên một `[[system]]` bỏ hệ thống đó và mọi liên kết của nó khỏi bản đồ: dùng cho công cụ
  dev (pbrain, skillkit) mà bản quét gói coi là gói dùng chung.
- Một id chỉ được nhắc trong liên kết mà bản quét thấy là gói thì thành nút loại gói; hệ thống đã khai
  thì giữ nguyên loại đã khai.
- Trang web tô màu nút theo `group`, ẩn liên kết loại `infra` lúc mở (một trình chạy app nối tới mọi app
  sẽ che hết liên kết nghiệp vụ), làm mờ nút không còn liên kết nào đang hiện, tự thu vừa khung.

Bước 0 trước đó vẫn giữ: quét nơi dùng gói bỏ qua comment, và file chép mang dấu `ported-from:` được
liệt kê cùng bên dùng gói.

## Chỗ lệch
- Bản đồ khai tay nên có thể lỗi thời: không có gì kiểm tra một liên kết còn đúng. Chấp nhận, vì liên
  kết ở mức hệ thống ít đổi; nếu thấy lệch nhiều thì mới tính tới gợi ý bằng quét.

## Liên quan
- mở rộng: [Sổ đăng ký nơi dùng gói chung sinh bằng quét](quyet-dinh-so-dang-ky-noi-dung-goi.md)
