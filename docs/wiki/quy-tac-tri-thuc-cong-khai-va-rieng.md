---
title: Tri thức công khai và tri thức riêng
type: rule
topic: nguyen-tac
summary: Quy trình, luật chung và sổ tay dùng được ở mọi máy thì đưa vào repo pbrain công khai; thông tin gắn với dự án, máy, khách hàng thì để ở repo kiến thức riêng của từng máy, và repo công khai không bao giờ nêu tên repo riêng đó.
tags: [wiki, bao-mat, extends, cong-khai]
status: active
trust: requested
verified: 2026-12-05
covers:
---
## Ý định
Chủ dự án yêu cầu (2026-12-05). Có hai nơi ghi tri thức dùng chung, phân theo câu hỏi "người ở máy
khác, công ty khác đọc có dùng được và có lộ gì không":

- **Repo pbrain công khai** (repo này, mã nguồn mở): quy trình, luật chung, sổ tay từng bước, quyết
  định thiết kế của pbrain và các gói trong `packages/`. Ví dụ: cách thêm control vào gói dùng chung,
  cách phát hành, luật không hồi quy. Viết sao cho máy nào cũng làm theo được.
- **Repo kiến thức riêng của mỗi máy hay mỗi nhóm** (nối vào dự án bằng `extends` trong
  `pbrain.toml`): tên dự án nội bộ, app nào dùng gói nào bản nào, máy chủ, đường dẫn trên máy, khách
  hàng, hợp đồng giữa các app nội bộ, quyết định riêng của tổ chức.

Luật:
1. Repo công khai **không nêu tên repo kiến thức riêng** của bất kỳ máy nào, cũng không nêu URL của nó.
   Mỗi máy đặt tên repo riêng tùy ý; trong tài liệu công khai gọi chung là "repo kiến thức riêng (khai
   trong `extends`)".
2. Repo công khai không chứa tên khách hàng, tên dự án nội bộ, tên máy chủ, địa chỉ IP, đường dẫn trên
   máy cá nhân, dữ liệu thật, khóa hay mật khẩu.
3. Một nội dung có cả phần chung lẫn phần riêng thì tách: phần chung lên repo công khai; phần riêng ở
   repo riêng, trỏ sang trang công khai bằng URL, không chép lại.
4. Trước khi push repo công khai, rà diff theo luật 1 và 2.

## Thực tế
- Repo này nối kho kiến thức qua `extends` (mẫu trong `pbrain.toml`); tri thức riêng hiện ra cho agent
  qua hook mở phiên và `pbrain reuse` như mọi tri thức khác.
- Sổ tay đầu tiên áp dụng luật này:
  [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md).

## Chỗ lệch
- Chưa có kiểm bằng máy cho luật 1 và 2; `pbrain check` chưa quét tên riêng trong diff của repo công khai.
- Gói `hub-embed` có adapter mang tên một SDK đăng nhập nội bộ (`hub_embed.contrib`), tên đó lộ trong mã
  và README. Chưa quyết định có đổi tên hay tách adapter ra khỏi repo công khai không.

## Liên quan
- xem thêm: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
- xem thêm: [Sổ đăng ký nơi dùng gói chung](quyet-dinh-so-dang-ky-noi-dung-goi.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Gói rule dùng chung đi theo bản pbrain, dự án chọn và nâng khi được nhắc](quyet-dinh-goi-rule-dung-chung.md)
<!-- /pbrain:refs -->
