---
title: Skill herdr chỉ gửi tới pane rảnh của đúng project, không giành pane sender khác đang dùng
type: decision
topic: skills
summary: herdr-comm.ps1 lọc pane theo git top level của project đích (bỏ worktree và repo khác trong cùng workspace), giữ lease khi đang dùng một pane, ưu tiên pane rảnh và còn trống, coi -PaneId là ưu tiên chứ không ép.
tags: [herdr, pane, worktree, lease]
status: active
trust: agreed
verified: 2026-12-06
verified_hash: 71cec8b7413ef27b
covers:
  - plugins/skills/herdr/src/scripts/herdr-comm.ps1
  - plugins/skills/herdr/src/SKILL.md
---
## Ý định
Chủ dự án báo hai lỗi (06/12/2026) khi các agent nhờ nhau qua skill herdr:

1. Pane đang bận vẫn bị gửi việc, trong khi cùng project có pane khác đang rảnh.
2. Pane thuộc worktree hoặc project khác vẫn nhận việc. Ví dụ: tab `private-knowledge` nằm trong workspace
   `projectbrain` nhưng mở một repo khác. Bên khác gửi việc cho pbrain thì tin lại rơi vào tab đó.

Yêu cầu: tin gửi cho một project chỉ tới pane của chính project đó. Trong các pane ấy, chọn pane thật
sự rảnh và không lấy pane đang phục vụ người khác.

## Thực tế
- **Đơn vị đích là project, không phải workspace.** Project của một pane là git top level của `cwd`.
  Vì vậy linked worktree và repo lồng nhau được tính là project khác. Thư mục không phải git thì dùng
  chính `cwd`. Project đích lấy theo thứ tự: pane của `-PaneId`, thư mục mà user nêu tên, checkout mà
  herdr báo cho workspace, pane có thư mục trùng label, rồi pane đầu của tab đầu. `-AnyProject` tắt bộ lọc.
- **Lease nằm trong herdr, không nằm trong file riêng của script.** Lease là token hiển thị của pane
  (`herdr pane report-metadata --token ... --ttl-ms`). Mọi agent thấy token này ở mục `tokens` của
  `agent list`/`agent get`, kể cả agent gửi raw không chạy script. `xw_lease=<pane gửi>` giữ pane từ
  lúc chọn tới lúc đọc xong reply, có TTL `TimeoutSec + 5 phút`, và pane đang bị giữ được tính là bận.
  `xw_last=<pane gửi>` có TTL `SessionIdleMinutes` và đánh dấu pane đang trong hội thoại của sender đó.
  herdr tự xoá token khi hết hạn, nên run bị ngắt giữa chừng không giữ pane mãi.
  Token không có compare-and-set. Vì vậy script kiểm rồi đặt token trong một mutex toàn máy
  (`herdr-comm-lease`), sau đó đọc lại để phát hiện sender raw ghi đè.
  Ban đầu lease được đặt trong `state.json`. Cách này bị bỏ vì agent gửi raw không thấy được nó.
- **Xếp hạng.** Thứ tự ưu tiên: `-PaneId`, kind được yêu cầu, pane chính sender này vừa dùng ở project
  đó, phiên còn trống, rồi `idle` hơn `done` (`done` là user chưa xem kết
  quả). Bị trừ điểm: pane mà sender khác dùng trong `SessionIdleMinutes`, và pane user đang focus.
  Trước đây `last_target` dùng chung cho mọi sender và hoà điểm thì xếp theo `pane_id`, nên pane cũ đang
  có việc (vd `w4:pA`) luôn thắng pane trống (`w4:pB`).
- **Phiên còn trống.** Claude Code giữ title mặc định `Claude Code` cho tới prompt đầu tiên. Agy có
  title luôn là `cmd.exe` nhưng chưa có `agent_session` cho tới prompt đầu tiên.
- **`-PaneId` chỉ là ưu tiên.** Pane đó bận thì script dùng pane rảnh khác cùng project. Script chỉ ép
  đúng pane khi có `-NoClear`, vì follow-up cần ngữ cảnh của pane đó, hoặc khi có `-StrictPane`.
- **Lần liên lạc đầu tính theo từng sender** (`touched` có khoá `sender>terminal`). Nhờ vậy tin của
  sender B không lọt vào ngữ cảnh hội thoại mà sender A đang có với pane đó.

## Chỗ lệch
- Agent gửi raw chỉ tôn trọng lease khi làm theo mục raw của SKILL.md, tức là đọc `tokens` rồi tự
  đặt `xw_lease`. herdr không chặn `agent prompt` vào pane đang bị giữ.
- Pane có `cwd` là thư mục con của repo (vd `repo/subdir`) vẫn được tính vào project của repo đó. Đây là
  chủ ý, vì git top level trùng nhau.

## Liên quan
- [[quy-tac-skill-nguon-duy-nhat]]: chỉ sửa trong `src/`, rồi build bằng `skillkit build`.
