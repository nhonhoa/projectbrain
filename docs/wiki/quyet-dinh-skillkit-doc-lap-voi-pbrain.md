---
title: Cài skill bằng skillkit, một tool độc lập với pbrain
type: decision
topic: skills
summary: Việc sinh và cài skill cho agent do skillkit làm; pbrain và skillkit không import nhau. Ngoại lệ - pbrain setup cài skill herdr khi máy có herdr.
tags: [skillkit, cai-dat]
status: active
trust: agreed
covers:
  - packages/skillkit/skillkit/cli.py::main
  - packages/skillkit/skillkit/install.py::install
  - packages/skillkit/skillkit/cli.py::_requirements_met
  - src/pbrain/agentskills.py::install_skill
sources:
  - packages/skillkit/README.md
  - README.md
  - setup.py
verified: 2026-12-07
verified_hash: 088f222862e80ec1
---
## Ý định
Chủ dự án chốt ngày 03/12/2026: cài skill là một tool riêng, chạy song song với pbrain. Repo phải hỗ
trợ tool đó, nhưng pbrain không cài skill và không phụ thuộc vào nó.

Lý do: pbrain lo tri thức của một dự án (wiki, case, reuse). Skill thì dùng cho agent ở mọi dự án, kể
cả người không dùng pbrain. Gộp hai việc vào một tool thì cài skill phải kéo theo pbrain, và pbrain phải
biết thư mục skill của từng agent.

Bản sinh cho từng agent vẫn được commit, để `/plugin install` từ marketplace và cách chép tay chạy được
mà không cần skillkit.

Ngoại lệ, chủ dự án chốt cùng ngày: skill `herdr` được cài lúc cài pbrain (`pbrain setup`) nếu máy đã
có herdr, vì ai dùng pbrain với agent trong pane herdr đều cần nó. Máy chưa có herdr thì bỏ qua: skill
gọi lệnh `herdr`, cài vào chỉ thêm mô tả vô dụng vào mọi phiên. Khi cài skill độc lập (không qua pbrain)
mà máy chưa có herdr thì phải hỏi lại người dùng về việc cài herdr, không lặng lẽ cài skill hỏng.

## Thực tế
`packages/skillkit/` là package riêng, chỉ dùng thư viện chuẩn, có các lệnh `build`, `check`,
`install`, `status`, `port` (alias và gợi ý port: [skill hướng tới các agent phổ biến](quyet-dinh-skill-ho-tro-agent-pho-bien.md)). Repo khai `skillkit.toml` ở gốc (`skills_dir = "plugins/skills"`).
`tests/test_skills_built.py` của pbrain gọi skillkit để kiểm bản sinh khớp nguồn. Đây là test của repo,
không phải code của pbrain.

Ngoại lệ herdr: `setup.py` chép mọi bản sinh `plugins/skills/*/<agent>/skills/*` vào wheel
(`pbrain/_bundled/<skill>/<agent>`), không thêm bản sao nào vào git; khi chạy từ mã nguồn (cài
editable) pbrain đọc thẳng `plugins/skills`. `pbrain setup` (`agentskills.install_skill`) chỉ cài khi
lệnh `herdr` có trong PATH, chỉ cho agent có thư mục cấu hình (`~/.claude`, `~/.gemini`, `~/.codex`), đánh dấu bản
chép bằng `.pbrain-skill.json`, làm mới bản của mình ở lần `setup` sau, gỡ nó khi `setup --uninstall`,
và không đụng thư mục nó không tạo (link hay bản chép của skillkit, thư mục tự làm).

Cài độc lập: `skill.toml` khai `[[requires]] command = "herdr"`; `skillkit install` thấy thiếu lệnh thì
in chỗ lấy herdr và hỏi có cài skill luôn không (`--yes` bỏ hỏi, không có terminal thì bỏ qua). Với
`/plugin install` hay chép tay không có chỗ để hỏi, nên SKILL.md dặn agent: không có lệnh `herdr` thì
dừng và hỏi người dùng có muốn cài herdr không.

Trước đây có lúc `pbrain setup` tự cài skill cho agy (commit 7acc784). Việc đó đã bị gỡ khi tách skill
ra `plugins/skills/`, và bản sót lại ở `.agents/skills/` đã bị xoá.

## Chỗ lệch
pbrain không tự cài herdr, chỉ hỏi và chỉ chỗ lấy: chưa có cách cài herdr chung cho mọi hệ điều hành.
Bản chép pbrain cài cho Claude Code và link của `skillkit install` đều nằm ở `~/.claude/skills/herdr`;
máy đã có link thì pbrain để yên, còn `skillkit install` gặp bản chép của pbrain thì coi là thư mục lạ,
chuyển vào thư mục backup rồi tạo link.
skillkit chưa có lệnh gỡ cài đặt: muốn gỡ thì xoá link hoặc thư mục trong thư mục skill của agent.
Chưa có hook git để `git pull` tự cập nhật bản chép của agy: sau khi pull, chạy `skillkit build`
hoặc `skillkit install`.

## Liên quan
- phụ thuộc: [Skill có một nguồn duy nhất, sinh bản theo agent](quy-tac-skill-nguon-duy-nhat.md)
- xem thêm: [agy không nạp skill qua junction](gotcha-agy-khong-nap-junction.md)
