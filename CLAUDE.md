<!-- pbrain:start -->
## Project knowledge (pbrain)

Managed by `pbrain init`; edit outside the markers.

- **The wiki holds what the code does not show**: decisions and their reasons, business rules,
  known gaps between intent and code, gotchas. Index: `docs/wiki/index.md`; conventions:
  `docs/wiki/SCHEMA.md`. Read the relevant page before changing an area it covers. The code
  says what the system does; the wiki says why and what it should do. If they disagree, do not
  pick a side yourself: record the gap on the page and ask the user. Find pages by topic in the
  index or with `pbrain wiki find <keywords>`; `pbrain wiki related <page or file>` lists neighbours.
- **Reuse first**: before writing a function, class, component, template or helper, run
  `pbrain reuse <3-5 purpose keywords>` and use what it finds. Register a new shared component
  in the reuse catalog in the same change.
- **Before reporting done**: run `pbrain check`. Fix every ERROR. For each wiki DRIFT warning,
  re-read the page: still accurate, run `pbrain wiki confirm <page>`; otherwise update the page
  or record the gap.
- **Write knowledge as you go**: when the session produces a decision, a business rule or a
  gotcha, add or update a wiki page. Do not write pages that restate what the code does. Small
  fixes need no page; the commit message is enough. Every new page needs `topic` (a declared one),
  `summary` and optionally `tags`. Never edit `index.md` or anything inside
  `<!-- pbrain:refs -->`: a hook runs `pbrain wiki sync` after wiki edits; otherwise run it before
  `pbrain check`.
- **Behavior cases** (`docs/wiki/cases/*.json`) pin down edge-case behavior of pure functions.
  A failing observed case means behavior changed by accident. To change behavior on purpose,
  record the decision as a wiki page first, then mark the case `decided`.
<!-- pbrain:end -->

## Quy ước riêng của repo này

Wiki viết tiếng Việt, tên file ASCII không dấu, bốn mục: Ý định, Thực tế, Chỗ lệch, Liên quan.
Repo công khai: không nêu dự án, dữ liệu hay hệ thống riêng. Trước khi xong việc chạy `pbrain check`.

Skill trong `plugins/skills/`: chỉ sửa `plugins/skills/<skill>/src/`, rồi chạy
`PYTHONPATH=packages/skillkit python -m skillkit build` (thư mục `claude/`, `agy/`, `codex/` là bản sinh, không sửa
tay). Quy tắc: `docs/wiki/quy-tac-skill-nguon-duy-nhat.md`.
Máy có agent mà skill chưa hỗ trợ (`skillkit status` báo `port`): đề xuất port theo
`skillkit port <skill> --agent <tên>`; xem `docs/wiki/quyet-dinh-skill-ho-tro-agent-pho-bien.md`.

<!-- pbrain:packs:start -->
<!-- pbrain:packs-version 0.18.1 -->
## Shared rules

Chosen in `pbrain.toml` `[packs]`, written by `pbrain packs sync`; edit outside the markers. Rules of this project and instructions of the user win over these.

Before the matching work, read the linked file:

- When a test suite takes more than a few minutes, or when adding, marking or running slow tests: [Test speed](docs/agent-rules/test-speed.md)
<!-- pbrain:packs:end -->
