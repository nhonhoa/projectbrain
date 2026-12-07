---
title: Tri thức công khai và tri thức riêng
type: rule
topic: nguyen-tac
summary: Repo công khai (khai [privacy] public) chỉ chứa thông tin công khai, kể cả trong lịch sử git và message commit; tên và thông tin riêng nằm ở share riêng gắn qua extends trong pbrain.local.toml không commit; pbrain check, hook commit-msg và pbrain privacy scan --history chặn bằng máy.
tags: [wiki, bao-mat, extends, cong-khai, privacy]
status: active
trust: requested
verified: 2026-12-07
verified_hash: 31c9a80c542c843c
covers:
  - src/pbrain/privacy.py
  - src/pbrain/config.py::PrivacyConfig
  - src/pbrain/init.py::install_public
---
## Ý định
Chủ dự án yêu cầu (2026-12-05, mở rộng 2026-12-06). Có hai nơi ghi tri thức dùng chung, phân theo câu
hỏi "người ở máy khác, công ty khác đọc có dùng được và có lộ gì không":

- **Repo công khai** (như repo này): quy trình, luật chung, sổ tay từng bước, quyết định thiết kế của
  pbrain và các gói trong `packages/`. Viết sao cho máy nào cũng làm theo được.
- **Share riêng** (repo kiến thức riêng của một máy hay một nhóm, nối bằng `extends`): tên dự án nội bộ,
  app nào dùng gói nào bản nào, máy chủ, đường dẫn trên máy, khách hàng, hợp đồng giữa các app nội bộ,
  điểm yếu bảo mật của hệ thống riêng, cấu hình cụ thể của một tổ chức.

Luật:
1. Repo công khai **không nêu tên share riêng** của bất kỳ máy nào, cũng không nêu URL của nó. Trong tài
   liệu công khai gọi chung là "repo kiến thức riêng (khai trong `extends`)". Vì vậy repo công khai khai
   `extends` trong `pbrain.local.toml` (git bỏ qua), không khai trong `pbrain.toml`.
2. Repo công khai không chứa tên khách hàng, tên dự án hay SDK nội bộ, tên máy chủ, địa chỉ IP, đường
   dẫn trên máy cá nhân, dữ liệu thật, khóa, mật khẩu, hay mô tả điểm yếu chưa sửa của hệ thống riêng.
   Số liệu khảo sát về các dự án riêng ("ba dự án", "hai bản PDK") cũng là thông tin riêng.
3. **Lịch sử cũng là nội dung.** Message commit, tên file cũ, nội dung đã xoá, tag và release đều công
   khai như bản hiện tại: AI quét toàn bộ lịch sử trong vài giây. Xoá ở bản mới chưa đủ; lỡ đẩy lên thì
   phải viết lại lịch sử và tạo lại repo trên GitHub (fork, cache, release cũ vẫn giữ bản cũ).
4. Nội dung có cả phần chung lẫn phần riêng thì tách: phần chung (lõi, tên chung) lên repo công khai,
   phần riêng (cấu hình, tên cụ thể) ở share riêng, trỏ sang trang công khai bằng URL. Ví dụ: adapter
   SSO của `hub-embed` mang tên chung (`hub_embed.contrib.oidc_sdk`), mỗi dự án tự khai module SDK của
   mình qua setting.
5. Danh sách từ cấm không nằm trong repo công khai (chính nó đã lộ tên). Nó nằm ở
   `~/.pbrain/private-terms.txt` của máy và `private-terms.txt` ở gốc share riêng.

## Thực tế
- Dự án khai `[privacy] public = true` (`pbrain init --public`): init ghi khai báo, thêm
  `pbrain.local.toml` vào `.gitignore`, cài hook commit-msg, và `--extends` khi đó ghi vào
  `pbrain.local.toml`.
- Từ cấm lấy từ ba nguồn: file của máy, file của share riêng, và tên thư mục các dự án khác đã đăng ký trên
  máy (`~/.pbrain/projects.json`), trừ tên dự án đang làm và `[privacy] allow`. Từ thường khớp nguyên
  từ, không phân biệt hoa thường, `-`/`_`/dấu cách thay nhau; `re:` là regex; `=> x` là chữ thay khi
  viết lại lịch sử.
- `pbrain check` báo lỗi khi file thay đổi chứa từ cấm (nên hook pre-commit chặn commit); báo cảnh báo
  khi repo công khai mà máy không có từ cấm nào. Hook commit-msg chạy `pbrain privacy msg`.
- `check --staged` quét nội dung trong index (đúng thứ sẽ được commit), không đọc bản trong working tree.
- Hook git đặt theo `git rev-parse --git-path hooks`. pbrain không ghi vào thư mục hook nằm ngoài repo,
  không sửa hook không phải shell (file không có shebang coi là shell), mỗi hook chỉ có một khối pbrain.
- `scripts/resync-rewritten-history.sh` chỉ tự xóa backup khi không còn gì ngoài các commit công khai;
  `git bundle --all` chỉ lưu ref nên commit trên detached HEAD hay reflog phải được gắn ref trước.
- `pbrain privacy scan --history` quét mọi blob, đường dẫn, message commit và tag; `pbrain privacy
  replacements` sinh file cho `git filter-repo --replace-text`. Kết quả in từ cấm đã che bớt.

## Chỗ lệch
- Máy chỉ bắt được tên đã có trong danh sách. Nội dung riêng không mang tên (mô tả điểm yếu, số liệu khảo
  sát, dữ liệu mẫu đặc thù một ngành) vẫn cần người hoặc agent rà khi viết.
- Máy không có danh sách (CI, máy mới) thì check chỉ cảnh báo; repo công khai được bảo vệ ở máy có share
  riêng.
- Dưới `--staged`, không đọc được nội dung trong index thì check báo lỗi. Nhưng khi lệnh git liệt kê file
  (`git diff --cached`, `privacy scan --history`) tự hỏng thì kết quả bị coi là rỗng và vẫn qua.
- File UTF-16 có byte NUL nên bị coi là nhị phân, không được quét.
- Dự án nằm trong thư mục con của repo git: chỉ file dưới thư mục đó được quét.
- Dưới `--staged`, các kiểm tra khác (ruff, wiki, cases, file rule) vẫn đọc working tree.
- Một repo có nhiều dự án pbrain: hook chỉ chạy cho một dự án, dự án còn lại phải thêm tay.
- Lịch sử repo này trước 0.16.0 có tên riêng; việc viết lại lịch sử và tạo lại repo làm sau khi các dự án
  dùng `hub-embed` đã chuyển sang bản không chứa tên riêng.

## Liên quan
- xem thêm: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
- xem thêm: [Sổ đăng ký nơi dùng gói chung](quyet-dinh-so-dang-ky-noi-dung-goi.md)
- xem thêm: [Lõi hub-embed không phụ thuộc framework](quyet-dinh-hub-embed-loi-khong-framework.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Gói rule dùng chung đi theo bản pbrain, dự án chọn và nâng khi được nhắc](quyet-dinh-goi-rule-dung-chung.md)
<!-- /pbrain:refs -->
