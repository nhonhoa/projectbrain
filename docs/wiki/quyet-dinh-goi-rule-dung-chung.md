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
Chủ dự án chốt (2026-12-06). Guideline chép tay giữa các repo sẽ lệch nhau theo thời gian. pbrain đóng
chúng thành **gói rule** để dự án chọn:

- Gói đi kèm bản phát hành pbrain. Repo trong `extends` có thể khai gói riêng trong `packs/`; gói của
  repo đó thay gói cùng tên của pbrain. Luật riêng của dự án đứng trên mọi gói.
- **Nhắc rồi nâng.** Nội dung gói chỉ đổi trong dự án khi có người chạy `pbrain packs sync`, xem diff
  và commit. Mở phiên và `pbrain check` chỉ nhắc. Instruction tự chảy vào mọi dự án thì một commit sai
  đổi hành vi agent khắp nơi mà không ai duyệt.
- Đợt đầu năm gói: `core` (luôn nạp), `refactor-safe`, `generalize`, `data-safety`, `web`. Đợt hai (2026-12-06) thêm `pdk` (bộ viết plugin cắm vào host) và `sdk` (SDK và API cho app sử dụng); `generalize` trỏ sang `pdk` khi họ module là plugin. Thêm dần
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
- Đợt năm (2026-12-10) thêm gói `dev-mode`: cách gắn gói `hub-features` (cổng phát hành dev/pilot/public và chế độ dev) vào dự án Django và các luật giữ cổng đúng; lý do thiết kế ở [hub-features](quyet-dinh-hub-features-phat-hanh-tinh-nang.md).
- Đợt bốn (2026-12-09) thêm gói `test-speed`, rút từ một suite hơn một nghìn test chạy 25–30 phút: đo trước, đổi hasher mật khẩu trong test, chạy song song bằng xdist chỉ cho lần chạy toàn bộ (không đặt `-n` trong addopts vì khởi động worker làm file lẻ chậm hơn), đánh dấu `slow` và chia tầng, tên database test riêng cho từng agent chạy cùng lúc.
- Đợt ba (2026-12-06) thêm gói `api` (endpoint và công cụ MCP): tra rồi dùng lại hoặc mở rộng trước khi tạo mới; cùng
  business thì một bên gọi lại bên kia (SSOT) và xử lý ngay khi gặp; danh mục route sinh từ app, có test kiểm.
  Chủ dự án quyết thêm: họ module cùng loại làm chung trước, riêng chỉ khi không khái quát được, lớp chung mặc định
  trả "không có" và nơi gọi hỏi capability chứ không hỏi tên plugin; manifest từ chối khóa lạ (đã siết ở các kit).
- Một nguồn cho luật SDK/PDK: nội dung luật nằm ở gói `pdk`, `sdk`, `generalize` (công khai); repo tri thức
  riêng chỉ giữ thực trạng từng dự án; CLAUDE.md của dự án chỉ giữ phần riêng và một dòng trỏ tới gói.
  Chỗ nào còn chép rời luật thì agent của dự án đó thay bằng con trỏ.
- Nơi hướng dẫn cũ mâu thuẫn, gói chọn một phía: mã khởi chạy đi trong fragment hoặc body chứ không đi
  trong path hay query; "khái quát khi có người dùng thứ hai" được bổ sung "hoặc nhu cầu không phụ thuộc
  module đó".
- Gói `pdk` thống nhất luật, không thống nhất mã: bộ kit chép sang nhiều repo vẫn lệch nhau. Gom mã thành
  một package dùng chung là việc khác, chưa quyết.
- Gói `pdk` và `sdk` rút từ các luật lặp lại ở nhiều bộ kit plugin và SDK; phần gắn với dự án cụ thể ở
  lại repo tri thức riêng.
- Chưa đo được agent có theo gói tốt hơn bản chép cũ hay không. Nghiên cứu đã dẫn cho thấy file chỉ
  dẫn được làm theo nhưng tăng tỷ lệ thành công không đáng kể và tăng chi phí, nên gói phải ngắn.
- Chưa luật nào trong gói được chặn bằng máy; việc tuân thủ dựa vào agent và người rà diff.

## Liên quan
- phụ thuộc: [Dự án tự biết pbrain của mình đã cũ](quyet-dinh-nhac-nang-pbrain-luc-mo-phien.md)
- xem thêm: [Giảm tải file quy tắc của agent](quyet-dinh-giam-tai-file-quy-tac-agent.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Hook xdist trong conftest làm pytest chết khi máy không cài xdist](gotcha-hook-xdist-thieu-optionalhook.md)
<!-- /pbrain:refs -->
