---
title: Hook của agy: báo lại qua overwriteResult, và cwd không đáng tin
type: gotcha
topic: hooks
summary: Hook sau tool của agy chỉ báo lại được bằng cách thay kết quả tool; lệnh hook dùng đường dẫn tương đối hỏng khi cmd có AutoRun đổi thư mục.
tags: [agy]
status: active
trust: agreed
covers:
  - src/pbrain/hooks.py::_is_agy
  - src/pbrain/hooks.py::post_tool_use
verified: 2026-12-03
verified_hash: 66dde7076bb30d93
---
## Ý định
Claude Code và agy nhận cùng một phản hồi sau khi ghi trang wiki: trang thiếu gì, index đã được
sync lại, trang nào được nhắc mà chưa link.

## Thực tế
Đã kiểm chứng bằng agy chạy thật (`agy -p`, 2026-12-03):
- Payload `PostToolUse` có `toolCall.args` là giá trị thường (`Path` là đường dẫn tuyệt đối), `error`
  (chuỗi rỗng khi thành công) và `result` là kết quả gốc của tool. Tài liệu agy nói hook không nhận
  `result`, nhưng thực tế có. Dấu ngoặc kép lồng nhau chỉ có trong file transcript, không có trong payload.
- Cách duy nhất để báo lại cho agent là `overwriteResult`: nó thay hẳn kết quả tool. Vì vậy
  `post_tool_use` chỉ trả trường này khi có điều cần báo và `error` rỗng, đặt `result` gốc lên đầu
  rồi mới tới ghi chú của pbrain. Trường hợp còn lại trả `{}`. Agent đọc được ghi chú ngay trong
  kết quả của lệnh ghi file.
- agy không tự chặn agent như `decision: block` của Claude Code. Hook Stop vẫn nhắc thêm một lần.

## Chỗ lệch
- Tài liệu agy ghi rằng hook chạy với cwd là thư mục chứa `hooks.json`. Trên Windows, agy chạy lệnh
  qua `cmd /c`, nên nếu registry có `Command Processor\AutoRun` đổi thư mục (ví dụ `cd /d ...`) thì
  cwd bị đổi trước khi lệnh chạy. Khi đó `python hooks/pbrain_run.py` (`AGY_RUN` trong
  `src/pbrain/init.py`) không tìm thấy file. agy cũng không truyền biến môi trường nào chỉ tới
  thư mục dự án.
  Cách xử lý đã chọn: lệnh hook vẫn dùng đường dẫn tương đối, đúng như tài liệu agy mô tả. Ghi
  đường dẫn tuyệt đối thì sẽ hỏng khi clone sang máy khác. Thay vào đó, AutoRun phải có điều kiện,
  và `pbrain init --hooks` cảnh báo khi gặp AutoRun có lệnh đổi thư mục mà không có điều kiện.
- Hook PreToolUse của agy lỗi hoặc không in JSON có `decision` thì agy **từ chối lệnh ghi**. Khi
  pbrain lỗi hoặc không tìm thấy, runner và `_run` in `{"decision": "allow"}` (xem
  [Hook luôn fail-open](quy-tac-hook-fail-open.md)). Hai trường hợp vẫn chặn ghi: không có `python`
  trên PATH, hoặc cwd sai.

## Liên quan
- xem thêm: [Hook luôn fail-open](quy-tac-hook-fail-open.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md) (xem thêm)
<!-- /pbrain:refs -->
