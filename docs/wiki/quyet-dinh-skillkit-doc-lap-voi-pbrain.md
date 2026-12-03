---
title: Cài skill bằng skillkit, một tool độc lập với pbrain
type: decision
topic: skills
summary: Việc sinh và cài skill cho agent do skillkit làm; pbrain và skillkit không import nhau.
tags: [skillkit, cai-dat]
status: active
trust: agreed
covers:
  - packages/skillkit/skillkit/cli.py::main
  - packages/skillkit/skillkit/install.py::install
sources:
  - packages/skillkit/README.md
  - README.md
verified: 2026-12-03
verified_hash: 6bc3354a1bd6bef8
---
## Ý định
Chủ dự án chốt ngày 03/12/2026: cài skill là một tool riêng, chạy song song với pbrain. Repo phải hỗ
trợ tool đó, nhưng pbrain không cài skill và không phụ thuộc vào nó.

Lý do: pbrain lo tri thức của một dự án (wiki, case, reuse). Skill thì dùng cho agent ở mọi dự án, kể
cả người không dùng pbrain. Gộp hai việc vào một tool thì cài skill phải kéo theo pbrain, và pbrain phải
biết thư mục skill của từng agent.

Bản sinh cho từng agent vẫn được commit, để `/plugin install` từ marketplace và cách chép tay chạy được
mà không cần skillkit.

## Thực tế
`packages/skillkit/` là package riêng, chỉ dùng thư viện chuẩn, có các lệnh `build`, `check`,
`install`, `status`. Repo khai `skillkit.toml` ở gốc (`skills_dir = "plugins/skills"`).
`tests/test_skills_built.py` của pbrain gọi skillkit để kiểm bản sinh khớp nguồn. Đây là test của repo,
không phải code của pbrain.

Trước đây có lúc `pbrain setup` tự cài skill cho agy (commit 7acc784). Việc đó đã bị gỡ khi tách skill
ra `plugins/skills/`, và bản sót lại ở `.agents/skills/` đã bị xoá.

## Chỗ lệch
skillkit chưa có lệnh gỡ cài đặt: muốn gỡ thì xoá link hoặc thư mục trong thư mục skill của agent.
Chưa có hook git để `git pull` tự cập nhật bản chép của agy: sau khi pull, chạy `skillkit build`
hoặc `skillkit install`.

## Liên quan
- phụ thuộc: [Skill có một nguồn duy nhất, sinh bản theo agent](quy-tac-skill-nguon-duy-nhat.md)
- xem thêm: [agy không nạp skill qua junction](gotcha-agy-khong-nap-junction.md)
