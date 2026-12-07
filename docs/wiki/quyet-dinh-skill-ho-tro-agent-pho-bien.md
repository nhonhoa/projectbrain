---
title: Skill hướng tới các agent coding phổ biến, port bởi chính agent đó, alias là skill nhỏ
type: decision
topic: skills
summary: Skill trong repo nhắm tới mọi agent coding phổ biến; agent mới được phát hiện trên máy và tự port, test rồi chia sẻ qua git; alias như /sam là một skill nhỏ sinh kèm.
tags: [skillkit, agent, alias, port]
status: active
trust: agreed
covers:
  - packages/skillkit/skillkit/config.py
  - packages/skillkit/skillkit/templates/port.md
sources:
  - https://code.claude.com/docs/en/skills
  - https://antigravity.google/docs/skills
  - https://learn.chatgpt.com/docs/build-skills
  - https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills
  - https://opencode.ai/docs/skills/
  - https://docs.grok.com/build/agents-window/skills
verified: 2026-12-07
verified_hash: f072c825b75efa76
---
## Ý định
Chủ dự án yêu cầu (03/12/2026) như sau.

**Phạm vi.** Skill trong `plugins/skills/` không chỉ dành cho Claude Code và agy. Skill phải hướng tới
các agent coding phổ biến: Claude Code, Antigravity (agy), Codex, Copilot CLI, OpenCode và Grok Build
(tên mới của Cursor).

**Port sang agent mới.** Khi máy có một agent mà skill chưa hỗ trợ, hệ thống phải gợi ý port. Người
port là chính agent đó: nó làm việc trong repo này, implement, test ngay trong agent đó theo đúng quy
trình, rồi chia sẻ qua git cho mọi người dùng.

Lý do port bởi chính agent đó: mỗi agent khác nhau ở thư mục skill, front matter, cách nạp link và tên
tool. Thông tin này đổi nhanh. Ví dụ: Gemini CLI đã ngừng cho người dùng cá nhân từ 18/06/2026 để
chuyển sang agy, và Cursor đã đổi thành Grok Build. Chỉ agent đang chạy thật mới test được skill có
kích hoạt và tên tool có đúng hay không. Vì vậy agent mới **chỉ được phát hiện**, không được tự khai
là đã hỗ trợ:
- `KNOWN_AGENTS` trong skillkit chỉ giữ thư mục home, thư mục skill và link tài liệu.
- `skillkit status` và `skillkit install` in một dòng gợi ý port.
- `skillkit port <skill> --agent <tên>` in quy trình.

Một agent chỉ vào `DEFAULT_AGENTS` sau khi đã port và test xong.

**Alias.** Chủ dự án muốn có lệnh ngắn `/sam` thay cho `/subagent-model-routing`, và alias phải đi
theo skill khi cài (qua `skillkit install` lẫn `/plugin install`). Alias được khai trong `skill.toml`
(`aliases = ["sam"]`) và sinh ra thành một skill nhỏ cho mỗi agent.

Alias không dùng file lệnh riêng của từng agent vì hầu hết agent đã biến mỗi skill thành lệnh
`/tên-skill`, còn agy không có định dạng lệnh riêng. Một skill nhỏ thì chạy được ở mọi nơi.

Trên Claude Code, alias có `disable-model-invocation: true`. Người dùng vẫn gõ `/sam` được, nhưng mô tả
của alias không bị nạp vào mọi phiên, nên alias gần như không tốn token.

Khi người dùng gọi alias thì coi như đã gọi skill gốc bằng tên. Ví dụ: chế độ delegate-first của
`subagent-model-routing` bật khi gọi `/sam`.

## Thực tế
Xem `packages/skillkit/` (`config.py`: `DEFAULT_AGENTS`, `KNOWN_AGENTS`; `build.py`: alias;
`templates/port.md`: quy trình port) và `AGENTS.md` ở gốc repo. Codex đọc `AGENTS.md` chứ không đọc
CLAUDE.md, nên file này trỏ về CLAUDE.md và nhắc chạy `skillkit status`.

Skillkit hỗ trợ `claude`, `agy` và `codex`. Trên Codex, `herdr`, `subagent-model-routing` và alias
`sam` được cài bằng bản chép vào `~/.agents/skills`. Mỗi skill khác vẫn cần port riêng.
Copilot CLI, OpenCode và Grok Build mới chỉ được phát hiện.

Đã thử trên Windows với Codex CLI 0.174.0 trong phiên mới. Gọi `$sam` để tra version đã
chọn `gpt-5.6-luna`, effort `low` và `fork_turns="none"`. Worker dùng `fork_turns="all"`
kế thừa lịch sử và đọc lại đúng đường dẫn từ yêu cầu gốc. Gọi `$subagent-model-routing`
để hỏi về đọc ảnh đã trả về `gpt-6.1-terra` và effort `low` hoặc `medium`.
Khi thử fork toàn lịch sử, dùng phiên CLI có lưu lịch sử. Phiên thử với `--ephemeral`
báo thiếu rollout của phiên cha.

## Chỗ lệch
- Một số agent (OpenCode, Grok Build, và Codex hay Copilot qua `~/.agents/skills`) đọc luôn thư mục
  skill của Claude, nên có thể đã thấy bản build cho Claude. Bản đó nhắc tới tool riêng của Claude Code,
  nên port vẫn cần thiết.
- pbrain có [hook cho Codex](tinh-nang-hook-tu-sync-wiki.md); Copilot và OpenCode chưa có hook.
  Gợi ý port hiện khi chạy `skillkit` hoặc khi agent đọc `AGENTS.md` của repo này.
- Tài liệu của các agent không nói gì về đường dẫn trên Windows hay việc nạp skill qua junction. Trên
  Windows, agent mới mặc định cài bằng bản chép (copy) cho tới khi test được.
- Alias trên agy hiện cả mô tả trong danh sách skill (tốn vài chục token), vì agy chưa có cờ tương
  đương `disable-model-invocation`.

## Liên quan
- phụ thuộc: [Skill có một nguồn duy nhất, sinh bản theo agent](quy-tac-skill-nguon-duy-nhat.md)
- xem thêm: [Cài skill bằng skillkit, một tool độc lập với pbrain](quyet-dinh-skillkit-doc-lap-voi-pbrain.md)
- xem thêm: [agy không nạp skill qua junction](gotcha-agy-khong-nap-junction.md)
