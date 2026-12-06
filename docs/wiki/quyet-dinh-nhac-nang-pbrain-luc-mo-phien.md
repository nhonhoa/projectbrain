---
title: Dự án tự biết pbrain của mình đã cũ, nhắc lúc mở phiên để agent của dự án tự nâng
type: decision
topic: nguyen-tac
summary: Bản phát hành cao nhất biết được trên máy lấy từ bản cài không editable đã chạy và tag v* của repo nguồn; session-start của dự án chạy bản cũ hơn in một dòng chỉ cách nâng, agent của dự án đó tự nâng và commit.
tags: [release, nang-cap, session-start]
status: active
trust: agreed
verified: 2026-12-04
verified_hash: 1727a77ad44112c7
covers:
  - src/pbrain/versions.py::latest_known
  - src/pbrain/versions.py::note_running
  - src/pbrain/versions.py::upgrade_hint
---
## Ý định
Một máy chạy pbrain từ nhiều bản cài: công cụ chung trên PATH, venv của từng dự án có ghim tag hoặc
không ghim. Sau mỗi bản phát hành, venv của các dự án đứng yên cho tới khi có người đi nâng từng chỗ
(lần 0.12.1 phải nhờ agent của ba workspace qua herdr). Chủ dự án muốn các dự án tự theo kịp.

Đã chốt (2026-12-04):

- **Không tự nâng, chỉ nhắc.** Nâng pbrain là đổi file ghim và venv của một repo; việc đó thuộc agent
  của chính repo đó, đúng nguyên tắc không sửa repo của workspace khác. Hook session-start in một dòng:
  bản đang chạy, bản mới hơn đã có trên máy, file ghim cần đổi, lệnh pip cần chạy.
- **"Bản mới nhất" là bản đã phát hành và đã có trên máy, không hỏi mạng.** Hai nguồn: phiên bản của
  một bản cài không editable từng chạy trên máy, và tag `vX.Y.Z` cao nhất của repo nguồn pbrain nếu repo
  đó đã đăng ký. Bản cài editable (checkout đang phát triển) không được tính, vì nó có thể mang số chưa
  phát hành; và nó cũng không bị nhắc.
- Không gọi mạng, không chặn gì; lỗi thì im lặng (hook fail-open).

## Thực tế
`src/pbrain/versions.py`, trạng thái ở `~/.pbrain/latest.json`, tính lại nhiều nhất mỗi giờ.
Chỉ có tác dụng với dự án đang chạy pbrain từ 0.13.0 trở lên: bản cũ hơn không có mã đọc file này.

## Chỗ lệch
- Máy chưa từng chạy bản mới (không bản cài không editable nào nâng, repo nguồn không đăng ký) thì
  không ai biết có bản mới: cơ chế chỉ lan bản đã có trên máy, không thay cho việc cài bản mới lần đầu.

## Liên quan
- phụ thuộc: [Đánh số phiên bản và quy trình release](quyet-dinh-phien-ban-va-release.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Gói rule dùng chung đi theo bản pbrain, dự án chọn và nâng khi được nhắc](quyet-dinh-goi-rule-dung-chung.md) (phụ thuộc)
<!-- /pbrain:refs -->
