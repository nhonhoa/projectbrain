---
title: Gói rule dùng chung đi theo bản pbrain, dự án chọn và nâng khi được nhắc
type: decision
topic: nguyen-tac
summary: Luật làm việc đã áp dụng tốt được đóng thành gói trong pbrain; dự án chọn gói, lõi nằm thẳng trong file quy tắc, phần còn lại đọc khi cần; cập nhật theo kiểu nhắc rồi nâng.
tags: [packs, rules, claude-md, release]
status: active
trust: agreed
covers:
sources:
  - https://code.claude.com/docs/en/best-practices
  - https://arxiv.org/abs/2602.11988
  - https://github.com/multica-ai/andrej-karpathy-skills
  - https://github.com/GoogleChrome/modern-web-guidance
verified: 2026-12-06
---
## Ý định
Chủ dự án chốt (2026-12-06). Các bộ guideline đang được chép tay giữa nhiều repo và các bản chép lệch
nhau. pbrain đóng chúng thành **gói rule** để dự án chọn:

- Gói đi kèm bản phát hành pbrain. Repo trong `extends` có thể khai gói riêng trong `packs/`; gói của
  repo đó thay gói cùng tên của pbrain. Luật riêng của dự án đứng trên mọi gói.
- **Nhắc rồi nâng.** Nội dung gói chỉ đổi trong dự án khi có người chạy `pbrain packs sync`, xem diff
  và commit. Mở phiên và `pbrain check` chỉ nhắc. Instruction tự chảy vào mọi dự án thì một commit sai
  đổi hành vi agent khắp nơi mà không ai duyệt.
- Đợt đầu năm gói: `core` (luôn nạp), `refactor-safe`, `generalize`, `data-safety`, `web`. Đợt hai (2026-12-06) thêm `pdk` (bộ viết plugin cắm vào host) và `sdk` (SDK và API cho app khách); `generalize` trỏ sang `pdk` khi họ module là plugin. Thêm dần
  khi phát sinh. Reuse-first đã nằm trong khối pbrain nên không có gói riêng.

Tiêu chuẩn của một gói:
- Mỗi luật ngăn một lỗi đã xảy ra, cụ thể và kiểm được. Không viết lời khuyên chung chung.
- Gói luôn nạp thật ngắn (khoảng 15 dòng). Gói khác có dòng "đọc khi nào".
- Không đưa quy ước mà mỗi dự án chọn khác nhau (độ dài dòng, ngưỡng file, độ phủ test).
- Theo [luật tri thức công khai và riêng](quy-tac-tri-thuc-cong-khai-va-rieng.md): không tên riêng.
- Nguồn ngoài thì viết lại bằng lời mình và dẫn nguồn. Bốn nguyên tắc trong `core` chịu ảnh hưởng từ
  repo cộng đồng "andrej-karpathy-skills" (README ghi MIT nhưng không có file LICENSE).
- Tri thức web lớn và đổi hằng tuần (Modern Web Guidance của Chrome) thì chỉ trỏ tới, không chép. Skill
  đó chạy `npx` bản mới nhất lúc dùng và gửi telemetry, nên gói `web` bảo agent hỏi trước khi cài.

## Thực tế
Gói ở `src/pbrain/templates/packs/`, lệnh ở `src/pbrain/packs.py` (`pbrain packs list|show|add|remove|sync`). `pbrain init --packs` và câu hỏi cuối của wizard chọn gói lúc cài; mặc định không chọn gì.

## Chỗ lệch
- Một nguồn cho luật SDK/PDK: nội dung luật nằm ở gói `pdk`, `sdk`, `generalize` (công khai); repo tri thức
  riêng chỉ giữ thực trạng từng dự án; CLAUDE.md của dự án chỉ giữ phần riêng và một dòng trỏ tới gói.
  Khảo sát 2026-12-06 thấy luật này còn chép rời ở nhiều CLAUDE.md và docs, việc thay bằng con trỏ do
  agent của từng dự án làm.
- Hai chỗ mâu thuẫn giữa các dự án đã được gói chọn một phía: mã khởi chạy đi trong fragment hoặc body
  (theo cách đã chạy ở một cổng nhắn tin) chứ không đi trong path hay query; "khái quát khi có người dùng
  thứ hai" được bổ sung "hoặc nhu cầu không phụ thuộc module đó". Chưa quyết: trang nhúng mang mã phiên
  trong path sống 2 giờ.
- Mã PDK của ba dự án (hai bản chung nguồn đã lệch nhau và một bản anh em) là ba bản chép riêng, không
  phải một package; gói `pdk` chỉ thống nhất luật, không thống nhất mã. Gom mã thành một package dùng
  chung là việc khác, chưa quyết.
- Gói `pdk` và `sdk` rút từ bản nháp luật ở repo kiến thức riêng (chưa được chủ dự án duyệt lúc viết) và
  từ khảo sát hai PDK; phần gắn với dự án cụ thể (lệch từng dự án, tên hệ thống) ở lại repo riêng.
- Chưa đo được agent có theo gói tốt hơn bản chép cũ hay không. Nghiên cứu đã dẫn cho thấy file chỉ
  dẫn được làm theo nhưng tăng tỷ lệ thành công không đáng kể và tăng chi phí, nên gói phải ngắn.
- Chưa luật nào trong gói được chặn bằng máy; việc tuân thủ dựa vào agent và người rà diff.

## Liên quan
- phụ thuộc: [Dự án tự biết pbrain của mình đã cũ](quyet-dinh-nhac-nang-pbrain-luc-mo-phien.md)
- xem thêm: [Giảm tải file quy tắc của agent](quyet-dinh-giam-tai-file-quy-tac-agent.md)
