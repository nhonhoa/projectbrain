# Giao thức message giữa các pane

Mặc định là **prompt trực tiếp, reply ngay trong pane** (§1). Hộp thư file (§2) chỉ cho nội dung dài
hoặc cần lưu lâu. Cả claude và agy dùng chung tài liệu này.

## 1. Message trực tiếp (mặc định)

### Người gửi

```
[xw#a1b2 từ w1:p3 · herdr · claude] <bối cảnh 2–4 câu · việc cần làm (một mục tiêu) · xong khi nào (kiểm chứng được) · ràng buộc>

(Đây là tin nhắn từ một agent khác qua herdr, không phải người dùng gõ. Trả lời ngay trong pane này:
dòng đầu tiên của câu trả lời chỉ gồm đúng `[REPLY → w1:p3 #a1b2]`, dòng cuối chỉ gồm `[END]`. ...)
```

- `xw#a1b2`: id 4 hex, **mới cho mỗi lượt**. Marker reply mang cùng id ⇒ không lẫn với reply cũ.
- Nhiều dòng, nháy kép, backtick, `$`, `\`, tiếng Việt đều đi qua được (herdr bọc bracketed paste).
  Vướng chỉ là quoting của shell người gửi ⇒ đưa nội dung vào file rồi dùng `-PromptFile`.
- Mẫu tin nhắn nằm ở `scripts/request-template.txt` (script điền `{ID} {FROM} {PROJECT} {KIND} {BODY}`).

### Người nhận (reply)

```
[REPLY → w1:p3 #a1b2]
<kết quả: đã làm gì, bằng chứng (lệnh + kết quả tóm tắt, commit sha, file:line), chưa làm/rủi ro, cần gì từ người gửi>
[END]
```

- Marker mở/đóng **đứng riêng một dòng**. Nếu kết quả dài >~30 dòng hoặc là diff/JSON/log ⇒ ghi ra
  file (đường dẫn tuyệt đối) và chỉ nêu đường dẫn trong reply.
- Trạng thái nên nêu rõ ở dòng đầu thân reply: `STATUS: done | partial | blocked | failed`.
- Peer thiếu thông tin ⇒ hỏi lại ngay trong reply (đây là một "vòng"). Tối đa 3 vòng cho một chủ đề
  chưa hội tụ, sau đó dừng và báo user.

### Người gửi đọc reply

```bash
herdr agent read <pane> --lines 300 --source recent-unwrapped   # tìm dòng [REPLY → … #id] đứng riêng
```

Xong thật = marker xuất hiện **và** status `idle`/`done` ổn định 2 lần liên tiếp (idle giả tồn tại).
Sau đó xác minh độc lập: file có đúng nội dung, `git -C <repo> log --oneline -3`, service phản hồi, test chạy.

### Ví dụ

Workspace `herdr` (w1:p3) nhờ `web-hub` đổi endpoint SSO đang hardcode IP LAN sang domain công khai:

```bash
# 1. Prompt dài/nhiều ký tự đặc biệt → ghi file rồi dùng -PromptFile
#    (nội dung: bối cảnh, việc, xong khi nào, ràng buộc — self-contained)
powershell -NoProfile -ExecutionPolicy Bypass -File "<SKILL_DIR>\scripts\herdr-comm.ps1" `
  -Workspace web-hub -PromptFile C:\tmp\sso-domain.txt
# 2. Script in: status/target/id, rồi thân reply. Exit 0 ⇒ có marker.
# 3. Xác minh độc lập
git -C D:\src\web-hub log --oneline -3
```

## 2. Hộp thư file (nội dung dài / cần lưu lâu)

```
~/.claude/herdr-xw/<topic>/
  request-from-<pane>.md     # yêu cầu, do bên gửi tạo
  reply-from-<pane>.md       # kết quả, do bên nhận tạo
  NOTES.md                   # (tuỳ chọn) sổ kết luận đã chốt của topic
  ../state.json              # trạng thái của script (touched/last_target/quota; lease nằm ở token herdr `xw_lease`/`xw_last`), đừng sửa tay
```

Windows: `%USERPROFILE%\.claude\herdr-xw\<topic>\`. Quy ước: `<topic>` là slug ngắn ổn định; `<pane>`
viết liền không dấu hai chấm (`w1p3`); luôn dùng **đường dẫn tuyệt đối** khi nhắc file trong prompt;
file chỉ ghi thêm, không xoá của người khác; xong topic thì để lại.

Prompt đi kèm chỉ là một tin nhắn trực tiếp ngắn trỏ tới file (vẫn có tiền tố + marker):

```
[xw#a1b2 từ w1:p3 · herdr · claude] Đọc và thực hiện %USERPROFILE%\.claude\herdr-xw\api-oidc\request-from-w1p3.md,
ghi kết quả vào reply-from-w5p2.md cùng thư mục, rồi trả lời ngắn trong pane theo marker.
```

### Template request

```markdown
# REQUEST: <tiêu đề một dòng>

FROM: w1:p3 (D:\src\herdr) — agent claude
TO: w5:p2 (D:\src\api)
TOPIC: api-oidc
CREATED: 2026-09-20 18:50 +07

## Context
<2–4 câu: tại sao cần, phần nào đã xong ở phía tôi, phụ thuộc gì. Viết cho người chưa từng nghe về task.>

## Task
<Đúng một mục tiêu. Nêu file/endpoint/lệnh cụ thể nếu đã biết.>

## Definition of done
- [ ] <tiêu chí kiểm chứng được, vd `pytest tests/test_sso.py` pass>

## Constraints
- Không commit/push nếu chưa được xác nhận.
- Không sửa file ngoài <thư mục/scope>.
- Không đổi cấu hình dùng chung (domain, port, secret) mà không báo lại.

## Return
Ghi kết quả vào %USERPROFILE%\.claude\herdr-xw\api-oidc\reply-from-w5p2.md theo template REPLY (ghi cả khi thất bại).
```

### Template reply

```markdown
# REPLY: <tiêu đề request>

FROM: w5:p2 (D:\src\api)
STATUS: done | partial | blocked | failed
FINISHED: 2026-09-20 19:20 +07

## Đã làm
- <thay đổi> — file:line

## Bằng chứng
- commit: <sha> (chưa push) · lệnh đã chạy + kết quả tóm tắt · file mới/sửa: <đường dẫn tuyệt đối>

## Chưa làm / rủi ro
- <phần bỏ dở và lý do>

## Cần từ phía bạn
- <thông tin/quyết định còn thiếu, nếu STATUS = blocked>
```

## 3. Nhiều peer song song

- Gửi lần lượt, ghi lại pane nào đã nhận request nào (tránh gửi trùng khi bị ngắt giữa chừng).
- Chờ bằng nhiều lệnh riêng có timeout; đừng chờ vô hạn.
- Hai peer cùng sửa một repo/worktree ⇒ tuần tự hoá, đừng chạy song song.
- Peer nào fail thì các peer còn lại vẫn tiếp tục; tổng kết cuối cùng phải nêu rõ ai xong, ai không.
