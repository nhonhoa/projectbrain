# Herdr — giao tiếp giữa các agent ở các pane khác nhau

Bạn đang chạy trong một pane của herdr. Các pane/workspace khác có agent riêng, mỗi agent là **một
đồng nghiệp độc lập, không chia sẻ context với bạn**. Skill này là giao thức làm việc với họ.

> Cài bằng `skillkit install herdr` trong repo projectbrain.
> `pbrain setup` tự cài skill này khi máy đã có herdr. `<SKILL_DIR>` bên dưới là thư mục chứa file này.

> **Máy chưa có herdr?** Nếu lệnh `herdr` không chạy được (không có trong PATH), dừng lại: báo user
> rằng skill cần herdr (https://github.com/herdrdev/herdr) và hỏi họ có muốn cài herdr không. Không
> tự cài, không thử gửi tin nhắn khi chưa có herdr.

Vai trò mặc định là **peer** (một pane nhờ pane khác). Nếu bạn là **orchestrator** điều phối nhiều
agent, theo runbook điều phối của bạn (nếu có) cho vòng đời agent, quota và vệ sinh session.

<!-- agent: codex -->
Trong Codex gọi `$herdr`. Script nằm trong `scripts/herdr-comm.ps1` cạnh file skill đã nạp.
<!-- /agent -->
Để chọn peer Codex dùng `-AgentKind codex`. Phiên mới của peer dùng `/new`; follow-up dùng
`-PaneId` và `-NoClear` để giữ lịch sử. Peer Codex giữ model và effort hiện tại.

## Cách dùng nhanh: script `scripts/herdr-comm.ps1` (khuyến nghị)

Script làm trọn quy trình bên dưới: chọn đích, kiểm status, `/clear` khi cần, gắn tiền tố + marker,
chờ, đọc reply. **Dùng `-PromptFile` cho prompt nhiều dòng/có ký tự đặc biệt** (tránh vỡ quoting shell).

```bash
# Hỏi agent ở workspace api (tự chọn pane phù hợp), prompt lấy từ file
powershell -NoProfile -ExecutionPolicy Bypass -File "<SKILL_DIR>\scripts\herdr-comm.ps1" -Workspace api -PromptFile "C:\tmp\ask.txt"
# Chỉ đích cụ thể / chỉ kind / prompt ngắn / không /clear / xem thử đích nào sẽ được chọn
... -PaneId w5:p2 -Prompt "câu hỏi ngắn"        # w5:p2 bận ⇒ dùng pane rảnh khác cùng project
... -PaneId w5:p2 -NoClear -Prompt "follow-up"  # follow-up: bắt buộc đúng pane đó (chờ nếu bận)
... -Workspace api -AgentKind claude -Prompt "..."
... -Workspace api -AgentKind claude -Model haiku -Prompt "file cấu hình SSO nằm đâu?"   # chọn model theo việc
... -Workspace api -Prompt "..." -NoClear          # follow-up, giữ ngữ cảnh
... -Workspace api -Prompt "..." -DryRun           # chỉ in ra đích + tin nhắn, không gửi
... -Query "hỏi claude bên api xem cấu trúc DB"   # câu tự nhiên (tự nhận workspace/kind)
```

Tham số: `-Workspace` (id/label/tên thư mục) · `-PaneId` (ưu tiên pane này; chỉ ép đúng pane khi
`-NoClear` hoặc `-StrictPane`) · `-AnyProject` (cho phép pane của project/worktree khác) · `-FromPane` (chỉ khi `HERDR_PANE_ID` trống — script
**không đoán** pane của mình từ focus) · `-AgentKind auto|agy|claude|...` ·
`-PreferKind agy|claude|codex|none` (mặc định `agy`, chỉ áp dụng khi có nhiều agent đang rảnh) ·
`-Model auto|keep|haiku|sonnet|opus|fable|flash_lite|flash|pro|neon|carbon|hydrogen` · `-Effort auto|keep|low|medium|high|xhigh|max` (xem mục
"Chọn model cho peer") · `-Prompt` ·
`-PromptFile` · `-Query` · `-NoClear` · `-ForceClear` · `-SessionIdleMinutes 30` · `-TimeoutSec 300` ·
`-WaitBusySec 600` · `-NoSanitize` · `-DryRun` · `-JsonOutput`.

Exit code: `0` ok · `1` lỗi · `2` không có agent · `3` đích blocked (chờ người) · `4` timeout (có bản
tail thô) · `5` peer không dùng marker (có bản tail thô, phải tự xác minh) · `6` mọi pane đã thử đều
hết quota (có tail thô; theo mục "Peer hết quota" bên dưới).

`-JsonOutput`: stdout chỉ gồm một object JSON (`status`, `code`, `pane`, `agent`, `model`, `effort`,
`model_note`, `reply`...; `-DryRun` thì `status: "dry_run"` kèm `request`); dòng tiến trình đi ra stderr.

**Khi gọi từ Bash tool của Claude**: đặt `timeout` lớn hơn `-TimeoutSec` + `-WaitBusySec` (tối đa 600000
ms) hoặc chạy nền (`run_in_background`).

## Quy tắc bất biến

1. **Không tự sửa repo của workspace khác.** Đọc file của họ thì được; mọi thay đổi phải nhờ agent
   sở hữu workspace đó thực hiện (tránh xung đột git/lock, mất dấu vết).
2. **Không chen ngang agent `working`/`blocked`.** Không gửi prompt, **không gửi `esc`**, không
   `ctrl+u` khi đích chưa idle/done. Đích đang bận ⇒ chọn **pane khác cùng loại đang idle/done**
   (cùng workspace trước), không có thì **đợi** (`herdr agent wait`, có timeout). `blocked` ⇒ đang chờ
   người: đọc pane, báo user, không gửi task mới.
3. **`/clear` là chủ đích của user**: lần liên lạc đầu tiên với một pane (hoặc sau >30 phút không
   tương tác) giao thức tự `/clear` pane đích để nó nhận task trên context sạch — **chỉ khi đích
   idle/done**. Follow-up cùng chủ đề dùng `-NoClear` (hoặc user nói "giữ ngữ cảnh"). Ngoài `/clear`
   này, **không tự chạy lệnh vòng đời trên pane người khác** (`/logout`, `pane close`, đổi tên, kill)
   trừ khi user yêu cầu rõ hoặc bạn là orchestrator.
4. **Không bao giờ prompt chính pane của mình** (tự deadlock). Pane mình: `echo $HERDR_PANE_ID` hoặc
   `herdr pane current`.
5. **Mọi message phải self-contained.** Peer không thấy hội thoại của bạn. Không viết "như đã bàn ở trên".
6. **Không tin "xong" khi chưa xác minh** bằng artifact thật (file, `git log`, service phản hồi, test).
   Đừng tin cả bản chép lại của peer: echo của agy từng làm rơi ký tự `\` và backtick — muốn kiểm tra
   tính toàn vẹn thì nhìn ô echo của prompt trong pane, không phải bản peer chép lại.

## Chọn kênh: trực tiếp hay file

Với peer Codex, script ghi nguyên yêu cầu vào file UTF-8 tạm trên máy dùng chung, gửi đường dẫn
vào pane rồi thu reply theo marker. Script xoá file khi lần gửi kết thúc.

- **Mặc định: prompt trực tiếp + reply ngay trong pane của peer** — user đọc được hội thoại trong pane.
  Herdr không giới hạn độ dài đáng kể (trần API 1 MiB) và bọc paste nên nhiều dòng an toàn; vướng chỉ
  ở quoting của shell phía bạn ⇒ dùng `-PromptFile`.
- **Dùng file hộp thư** (`~/.claude/herdr-xw/<topic>/`, xem `references/protocol.md`) chỉ khi:
  đặc tả/hợp đồng cần lưu lâu (schema, endpoint, redirect URI…), diff/JSON/log, hoặc nội dung
  hơn ~30 dòng (reply dài bị `agent read` cắt cụt). Trong prompt/reply chỉ nêu đường dẫn tuyệt đối.
- Pane có thể bị `/clear` bất cứ lúc nào: quyết định đã chốt trong hội thoại phải ghi vào nơi bền
  (file kết quả, `NOTES.md` của topic, commit, memory).

## Chọn đích

Với yêu cầu mới, trong các pane đúng project và loại agent đã chọn, ưu tiên phiên trống
(mới mở hoặc đã clear) trước điểm ưu tiên pane và lịch sử liên lạc. `-NoClear` và
`-StrictPane` vẫn giữ đúng đích đã chỉ định. Pane đang bận hoặc có lease của sender khác
tiếp tục bị loại.

Nguồn sự thật là `herdr agent list` (mỗi entry có `agent` kind, `agent_status`, `cwd`, `pane_id`,
`terminal_id`). Chọn theo **`cwd`/pane id**, không tin label. Target hợp lệ của `herdr agent *` chỉ là
`wN:pM` hoặc tên đặt bằng `herdr agent rename`.

**Đúng project.** Một workspace có thể chứa tab của project khác hoặc của worktree (vd một tab
mở `other-repo` trong workspace `my-repo`). Script xác định project đích (thư mục user nêu, checkout
của workspace, pane có thư mục trùng label, hoặc pane đầu của tab đầu) rồi **chỉ xét pane có cùng git
top level**: worktree hay repo khác đều bị bỏ qua (in ra dòng `Skipping panes...`). `-AnyProject` để tắt.

Thứ tự (script làm sẵn), chỉ trong các pane `idle`/`done` không bị sender khác giữ:
`-PaneId` ▸ kind user chỉ định ▸ pane chính mình vừa liên lạc ở project đó (giữ mạch hội thoại) ▸ phiên
Claude còn trống (title mặc định `Claude Code`) ▸ `idle` hơn `done` (`done` = user chưa xem kết quả)
▸ kind ưu tiên (`agy`, trừ khi vừa báo hết quota <10 phút). Phiên trống: claude còn title mặc định
`Claude Code`; agy chưa có `agent_session` (agy chỉ báo session sau prompt đầu, title luôn là `cmd.exe`).
Bị trừ điểm: pane **sender khác** vừa dùng (token `xw_last`, đang là hội thoại của họ), pane user đang focus.

**Không giành pane: lease bằng token của herdr.** Script đặt token trên pane đích (thấy được trong
`herdr agent list`/`agent get`, mục `tokens`, mọi agent đều đọc được):

| Token | Giá trị | Sống bao lâu | Ý nghĩa |
|---|---|---|---|
| `xw_lease` | `<pane gửi>#<mã run>` (raw: `<pane gửi>`) | tới khi đọc xong reply (TTL `-TimeoutSec` + 5 phút) | pane đang phục vụ một run: mọi run khác, kể cả run khác từ cùng pane, coi là **bận** |
| `xw_last` | pane gửi | `-SessionIdleMinutes` | pane đang trong hội thoại của sender đó: sender khác tránh nếu còn pane khác |

herdr tự xoá token khi hết TTL, nên script bị ngắt cũng không giữ pane mãi. "Lần liên lạc đầu" (để
`/clear`) tính theo từng sender; ngoài ra nếu `xw_last` là sender khác (họ đã nói chuyện với pane sau mình) thì vẫn
`/clear`. Nhờ vậy tin của sender này không rơi vào ngữ cảnh hội thoại của sender kia.

Không có pane rảnh ⇒ đợi (tối đa `-WaitBusySec`), toàn `blocked` ⇒ báo user. Project không có agent
loại được yêu cầu ⇒ dùng agent thật sự đang chạy ở đó. Xem trước lựa chọn và điểm từng pane: `-DryRun`.

## Chọn model cho peer

Giao việc sang pane khác giống spawn một subagent: **model do tác vụ quyết định, không dùng model
mặc định của pane** (thường là opus hoặc Gemini 4 Hydrogen). Chọn `-Model`/`-Effort` theo bảng định
tuyến của skill `subagent-model-routing` (`plugins/skills/subagent-model-routing/` trong repo này), không chép
bảng sang đây. Ánh xạ nhanh cho việc nhờ peer:

| Việc nhờ peer | Claude (`-Model` / `-Effort`) | Agy (`-Model` / `-Effort`) |
|---|---|---|
| Hỏi/tra cứu trong repo của họ (đường dẫn, cấu hình, schema, "X nằm đâu") | `haiku` / `low` | `flash_lite` / `low` (`gemini-4-neon-low`) |
| Implement/sửa theo brief rõ, có test; cập nhật docs; trả lời cần phán đoán vừa | `sonnet` / `medium` | `flash` / `medium` (`gemini-4-carbon-medium`) |
| Thiết kế/review, hợp đồng giữa hai repo, quyết định khó đảo ngược | `opus` / `medium` | `pro` / `medium` (`gemini-4-hydrogen-medium`) |
| Security, debug không có repro | `opus` / `high` | `pro` / `high` (`gemini-4-hydrogen-high`) |

- Truyền `haiku|sonnet|opus` cho đích `agy` hoặc `flash_lite|flash|pro` cho đích `claude` đều tự ánh xạ sang tier tương ứng (cũng nhận tên họ trực tiếp `neon|carbon|hydrogen`).
- Không truyền gì (`auto`): pane vừa `/clear` ⇒ `sonnet`/`medium` (claude) hoặc `flash`/`medium` (`gemini-4-carbon-medium`, agy — dòng "khi phân vân" của bảng);
  follow-up `-NoClear` ⇒ giữ model hiện tại (`keep`). Truyền `-Model` khi follow-up thì Claude hỏi
  "Switch model?" (đọc lại history, tốn token hơn); script tự xác nhận, nhưng chỉ nên đổi khi thật cần. Agy đổi trực tiếp không hiện hộp thoại.
- `-Effort auto` theo model: `haiku`/`flash_lite` ⇒ `low`, còn lại ⇒ `medium`.
- Agy: model id là `<họ>-<effort>`, script **đối chiếu với `agy models` lúc chạy** (không tin bảng cứng):
  thiếu effort đó ⇒ lấy effort gần nhất cùng họ (bằng nhau thì lấy thấp hơn; vd `carbon-xhigh` ⇒
  `carbon-high`); `max` ⇒ `xhigh`. Họ không còn trong danh sách (agy đổi dòng model) ⇒ **giữ model hiện
  tại + cảnh báo**, không đoán; khi đó sửa bảng họ trong `Resolve-ModelPlan`.
- Bên trong:
  - **Claude Code**: `/model X` và `/effort Y` **ghi luôn làm mặc định toàn cục** vào
    `~/.claude/settings.json` (`model`, `modelSettings.<id>.effortLevel`). Script chụp file trước, đổi,
    rồi ghi trả lại (khóa bằng mutex); phiên peer vẫn giữ model mới. Nếu file bị thay đổi chỗ khác trong
    lúc đó, script không ghi đè mà cảnh báo (`model_note`), cần tự kiểm tra.
  - **Agy**: `/model <id>` và `/effort <level>` chạy trực tiếp (không hộp thoại xác nhận, kể cả khi đã có history) nhưng cũng **ghi luôn** `"model"` vào `~/.gemini/antigravity-cli/settings.json`. Script chụp file, đổi bằng `/model <family>-<effort>` (hoặc `/effort` nếu `-Model keep`), rồi ghi trả lại (mutex `herdr-agy-settings`); phiên peer vẫn giữ model mới.
- Raw (không dùng script): gửi `/model` thì phải tự khôi phục `settings.json` tương ứng như trên.
- Khởi tạo mới trong pane trống: `claude --model sonnet` hoặc `agy --model gemini-4-carbon-medium` (cờ CLI chỉ áp cho phiên đó, không ghi `"model"` vào settings: đã kiểm với claude 2.1.335 và agy 1.5.22).

## Giao thức message (trực tiếp)

Người gửi (script tự thêm; nếu gửi raw thì tự viết đúng dạng này):

```
[xw#<id> từ <pane gửi> · <project> · <kind>] <nội dung self-contained: bối cảnh, việc cần, xong khi nào, ràng buộc>

(Trả lời ngay trong pane này: dòng đầu chỉ gồm đúng `[REPLY → <pane gửi> #<id>]`, dòng cuối chỉ gồm `[END]`. ...)
```

- `<id>` = 4 ký tự hex ngẫu nhiên, **duy nhất mỗi lượt** — để không lẫn với reply cũ trong scrollback.
- Tiền tố `[xw#… từ …]` giúp user và peer phân biệt tin từ agent khác với tin user tự gõ.
- Người nhận: khi thấy tiền tố `[xw#…]`, trả lời trong pane theo đúng dạng marker ở trên.
- Một request = một mục tiêu. Tối đa **3 vòng** qua lại cho một chủ đề chưa hội tụ ⇒ dừng, báo user
  (`herdr notification show ...`), không ping-pong vô hạn.

## Nếu không dùng script (raw)

Vẫn phải tuân đủ quy tắc: kiểm status trước, tiền tố, marker, xác minh.

```bash
herdr pane current ; herdr agent list                 # định vị mình + bản đồ agent (xem cwd, tokens)
# pane có tokens.xw_lease là pane khác => đang bận, chọn pane khác. Còn trống thì giữ nó (TTL 15 phút):
herdr pane report-metadata w5:p2 --source herdr-comm --token xw_lease=<pane mình> --ttl-ms 900000
herdr agent prompt w5:p2 "<tin nhắn theo giao thức>" --wait --until idle --timeout 20000
herdr agent wait w5:p2 --until idle --timeout 300000  # rồi kiểm tra
herdr agent read w5:p2 --lines 200 --source recent-unwrapped   # tìm dòng [REPLY → … #id] đứng riêng một dòng
herdr pane report-metadata w5:p2 --source herdr-comm --clear-token xw_lease   # trả pane khi đọc xong
```

Chỉ gửi tới pane có `cwd` thuộc đúng project (cùng git top level); tab của repo khác hay worktree
trong cùng workspace không phải đích.

**Status của herdr không đủ để biết peer rảnh/đã xong** — agy từng báo `idle` liên tục >12s trong khi
đang chạy tool (idle giả). Script vì vậy dùng thêm hai tín hiệu: (a) nội dung pane không đổi giữa các
lần đọc, (b) cuối pane không có dấu hiệu đang chạy (spinner braille, `esc to cancel/interrupt`,
`thinking...`). Trước khi gửi: `Confirm-Idle` (2 mẫu cách 2s). Xong thật khi: marker `[REPLY → … #id]` đã
xuất hiện **và** trạng thái idle + pane ổn định 2 lần liên tiếp cách 3s. Reply không có marker (peer bỏ
qua giao thức) ⇒ script trả tail thô, exit code 5, phải tự xác minh.

## Bẫy đã gặp

- **Dán mà không submit** (Claude CLI): herdr trả `agent_prompt_stalled`. Chỉ `send-keys enter` **khi thấy
  chính text của mình nằm trong ô nhập**: script kiểm id `xw#…` trên màn hình, hoặc ô `[Pasted text #N …]`
  ở ~8 dòng cuối, vì Claude Code thu gọn paste dài/nhiều dòng thành ô đó và id không còn hiện.
- **Text mờ trong ô nhập của Claude Code là GỢI Ý (autosuggestion), không phải input** (vd `❯ Đã bấm
  Restart rồi`). Chưa ai gõ/gửi; đừng coi là user đã trả lời, đừng `send-keys enter` để "giúp gửi". Muốn
  biết thực hư thì đo trạng thái thật (tiến trình, mtime file, log, service).
- **Agy nuốt ký tự đầu nếu gửi ngay sau `/clear`**: cần chờ ~1.8s (script đã chờ + xác nhận idle lại).
- **Agy không có `agent_session`/title `cmd.exe`** ở một số pane: vẫn là agent hợp lệ nếu `agent list`
  liệt kê kind + status; nhưng nếu status kẹt `unknown` thì kiểm bằng `herdr agent explain <pane>`.
- **Phát hiện quota**: chỉ khi **không có** marker reply và cụm lỗi (`RESOURCE_EXHAUSTED`, `quota
  exceeded`, `rate limit reached/exceeded`, `Too Many Requests`, `model capacity exhausted`) nằm trong
  ~15 dòng cuối. Không khớp chuỗi trần như `429` (hai agent bàn về HTTP 429 sẽ báo oan).
- **Trả lời thay peer đang `blocked`**: chỉ khi nằm gọn trong phạm vi user đã giao và rủi ro thấp/khả
  hồi; phải nói rõ trong tổng kết là bạn quyết, không phải user. Việc cần thao tác vật lý của người
  (bấm nút UI, quyền admin) thì báo user, đừng giả vờ đã xong.

## Sự cố thường gặp

| Triệu chứng | Xử lý |
| --- | --- |
| `agent_not_found` | target sai — chỉ nhận `wN:pM`/tên `agent rename`; chạy lại `herdr agent list` |
| Báo `working` nhưng thực ra treo | đọc pane 2 lần cách ~30s; không đổi ⇒ stall. Báo user (esc chỉ khi user cho phép) |
| Peer hết quota (exit `6`) | script đã thử các pane khác cùng workspace; hết pane thì <1h tới lúc reset ⇒ chờ, lâu hơn ⇒ báo user (đăng nhập tài khoản khác) hoặc giao cho agent loại khác; peer chặn critical path thì fallback sớm |
| Pane chỉ có shell | `herdr agent start <name> --kind claude --pane wN:pM` (hoặc `herdr pane run wN:pM claude`, rồi `herdr agent list`). Khởi tạo agy: `herdr pane run wN:pM agy` |
| Đọc pane bị cắt | tăng `--lines`, dùng `--source recent-unwrapped`, hoặc bảo peer ghi file |
| Không rõ vì sao trạng thái sai | `herdr agent explain <target>` |

Cần user can thiệp thì báo nổi bật: `herdr notification show "w5 cần đăng nhập lại" --body "..." --sound request`

## Khi KHÔNG dùng skill này

- Việc nằm trong repo/workspace hiện tại → tự làm.
- Chia nhỏ việc trong chính session này → dùng công cụ subagent của phiên hiện tại.
- Chỉ cần đọc code project khác → đọc file trực tiếp, đừng làm phiền agent của họ.

## Tham khảo

- `references/protocol.md` — format message trực tiếp, template file hộp thư, ví dụ đầy đủ.
- `references/commands.md` — sổ tay lệnh `herdr` CLI.
- `scripts/herdr-comm.ps1` + `scripts/request-template.txt` — script dùng chung và mẫu tin nhắn.
