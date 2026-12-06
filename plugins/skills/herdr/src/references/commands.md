# Sổ tay lệnh herdr CLI (cho điều phối cross-workspace)

Đã đối chiếu với `herdr 0.7.5-preview`. Mọi lệnh trả JSON một dòng trên stdout.

## Khám phá

```bash
herdr pane current                     # pane của chính bạn (pane_id, cwd, workspace_id)
herdr workspace list                   # label, agent_status, pane_count từng workspace
herdr agent list                       # MỌI agent: pane_id, agent kind, agent_status, cwd, terminal_id, terminal_title
herdr agent get <target>               # chi tiết một agent
herdr pane list --workspace w5         # panes trong một workspace (kể cả pane không phải agent)
herdr agent explain <target>           # vì sao trạng thái detect ra như vậy
```

`agent_status`: `idle` | `working` | `blocked` | `done` | `unknown`.

**Target của `herdr agent *`**: pane id `wN:pM`, hoặc tên đặt bằng `herdr agent rename`.
Label workspace và tiêu đề terminal **không** dùng làm target được.

## Gửi việc

```bash
herdr agent prompt <target> "<text>"                       # submit prompt
herdr agent prompt <target> "<text>" --wait --until idle --timeout 900000
herdr agent send-keys <target> enter                       # submit thủ công nếu prompt không tự chạy
herdr agent send-keys <target> ctrl+u                      # xoá dòng đang nhập (chỉ khi đích idle/done)
herdr agent send-keys <target> esc                         # ngắt turn — CHỈ khi user cho phép; không dùng để "dọn" pane đang working
# Lease (token hiển thị, có TTL; đọc lại ở "tokens" của agent list/get)
herdr pane report-metadata <pane> --source herdr-comm --token xw_lease=<pane mình> --ttl-ms 900000
herdr pane report-metadata <pane> --source herdr-comm --clear-token xw_lease
```

Lời gọi cấp cao (chọn đích, kiểm status, `/clear`, marker, chờ, đọc reply) đã có sẵn trong
`scripts/herdr-comm.ps1` — xem `SKILL.md`. Lỗi của herdr (JSON `{"error":...}`) được in ra **stderr**,
không phải stdout: khi viết script phải bắt cả hai luồng.

Ghi chú về `--wait`: nếu agent đang không chạy, herdr đòi thấy state đổi trong 5000ms, không thì
trả `agent_prompt_stalled`. `--wait` không theo dõi từng turn — nếu agent đang `working` sẵn thì
turn cũ kết thúc cũng khớp. Vì vậy luôn kiểm tra agent `idle`/`done` **trước khi** gửi.

## Chờ

```bash
herdr agent wait <target> --until idle --timeout 600000
herdr agent wait <target> --until done --until blocked --timeout 900000
herdr pane wait-output <pane> --match "BUILD OK" --timeout 300000
herdr pane wait-output <pane> --regex "error|panic" --timeout 300000
```

Không `--timeout` = chờ vô hạn; luôn đặt timeout khi điều phối.

## Đọc output

```bash
herdr agent read <target> --lines 120
herdr agent read <target> --lines 200 --source recent-unwrapped   # không bị wrap, dễ grep
herdr pane read <pane> --lines 200 --source visible               # đúng những gì đang hiển thị
```

`--source`: `visible` (khung hiện tại) | `recent` (mặc định) | `recent-unwrapped` | `detection`.
Output có thể bị cắt — nếu cần nội dung dài/chính xác, bảo peer ghi ra file thay vì đọc pane.

## Pane / shell

```bash
herdr pane run <pane> <command>...            # chạy lệnh trong pane (pane phải ở shell prompt)
herdr pane send-text <pane> "<text>"          # gõ text thô, không Enter
herdr pane split --pane w5:p1 --direction down --cwd D:\src\api --no-focus
herdr pane read <pane> --lines 80
```

## Khởi tạo agent trong pane trống

```bash
herdr agent start <name> --kind claude --pane w5:p3 --timeout 60000
herdr agent start <name> --kind agy    --pane w5:p3
# kind hỗ trợ: pi claude codex gemini cursor devin agy cline omp mastracode opencode
#              copilot kimi kiro droid amp grok hermes kilo qodercli maki
```

Pane phải đang ở shell prompt. Nếu `agent start` lỗi (đã gặp trên Windows):

```bash
herdr pane run w5:p3 claude
herdr agent list            # xác nhận pane đã được nhận diện là agent
```

## Workspace / tab

```bash
herdr workspace create --cwd D:\src\foo --label foo --no-focus
herdr workspace focus w5
herdr tab list
```

Không đóng workspace/pane của người khác trừ khi user yêu cầu.

## Thông báo cho user

```bash
herdr notification show "Cần đăng nhập lại account agy" \
  --body "w2:p1 hết quota, chờ user login" --sound request --position top-right
```

## Lỗi hay gặp

| JSON error | Nghĩa |
| --- | --- |
| `agent_not_found` | target không phải pane id hợp lệ / tên agent chưa đặt |
| `agent_prompt_stalled` | đã gửi nhưng agent không đổi trạng thái trong 5s — thường do chưa submit (gửi `enter`) hoặc agent treo |
| `timeout` | hết `--timeout`; kiểm tra pane bằng `agent read` trước khi gửi lại |

## Chạy CLI từ trong session herdr (debug build của chính repo herdr)

```bash
env -u HERDR_SOCKET_PATH -u HERDR_CLIENT_SOCKET_PATH cargo run -- <command>
```

Chỉ cần khi test bản debug; điều phối bình thường dùng `herdr` đã cài.
