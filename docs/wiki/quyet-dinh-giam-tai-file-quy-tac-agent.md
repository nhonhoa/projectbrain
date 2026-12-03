---
title: Giảm tải file quy tắc của agent khi onboard, để lại khối link đọc khi cần
type: decision
topic: wiki
summary: Onboard đo CLAUDE.md, AGENTS.md, GEMINI.md; mục không cần cho mọi task được chuyển ra wiki hoặc file riêng, file quy tắc giữ khối link kèm điều kiện đọc.
tags: [onboard, token, claude-md]
status: active
trust: agreed
covers:
  - src/pbrain/rules.py::apply
  - src/pbrain/rules.py::check_rule_files
  - src/pbrain/rules.py::split_sections
  - src/pbrain/templates/onboard/guide.md
sources:
  - src/pbrain/onboard.py
verified: 2026-12-03
verified_hash: ef503485524329df
---
## Ý định
Chủ dự án nhận thấy nhiều agent viết spec và tri thức dạng wiki thẳng vào CLAUDE.md hoặc AGENTS.md.
Các file này được nạp nguyên văn vào mọi phiên, kể cả việc nhỏ, nên tốn token, chiếm context và làm
loãng các quy tắc thật sự quan trọng. Vì vậy khi onboard một dự án, pbrain quét luôn các file này.

Mục nào không cần cho hầu hết mọi task thì chuyển ra chỗ khác: vào wiki (quyết định, quy tắc, gotcha),
`docs/specs/` (spec dài), file quy tắc lồng trong thư mục con (quy tắc chỉ đúng cho thư mục đó), hoặc
`docs/` (quy trình dài, ít dùng).

Yêu cầu chính của chủ dự án: sau khi chuyển, file quy tắc tự có một khối link
(`<!-- pbrain:moved:start -->` … `end`). Mỗi dòng ghi *khi nào* cần đọc và link tới nơi đã chuyển.
Nhờ vậy agent không chạy pbrain (không có hook, không cài gói) vẫn thấy link và tự đọc khi gặp việc
tương ứng. Đây là cách nạp khi cần, không phụ thuộc vào công cụ.

Chia việc theo [quyết định onboard bằng subagent rẻ](quyet-dinh-onboard-bang-subagent-re.md):
- pbrain đo token, tách mục theo heading, kiểm tra kết quả, rồi xoá mục và ghi khối link. Toàn bộ là
  code tất định, không gọi LLM.
- Subagent rẻ chỉ phân loại từng mục, kèm câu trích nguyên văn.

Các nguyên tắc an toàn:
- Mặc định là **giữ**. Mục có độ tin thấp được coi như giữ.
- Mục bị đề xuất **xoá** phải được người dùng duyệt từng mục.
- Mục chỉ được gỡ khỏi file quy tắc khi câu trích của nó đã có ở đích, để không mất chữ nào.
- Lệnh gỡ mặc định chỉ in diff; khi ghi thì lưu bản sao lưu trước.
- Khối do pbrain quản lý và khối link không bao giờ bị phân loại hay xoá.

`pbrain check` báo lỗi khi một link trong khối link trỏ tới file không còn tồn tại, ví dụ khi trang
wiki bị đổi tên, vì link hỏng làm agent mất đường tới tri thức đã chuyển. `pbrain check` cũng cảnh báo
khi file quy tắc vượt ngân sách `[rules] max_tokens` (mặc định 2500), để file không phình lại về sau.

Điều này sửa một phần quyết định cũ "file quy tắc không phải nguồn". File quy tắc vẫn không được
*nhân bản* sang wiki như tài liệu thường, vì agent đã đọc nó ở mọi phiên. Nhưng nay nó là đối tượng
để *giảm tải*: nội dung được chuyển đi chứ không sao chép.

## Thực tế
Code nằm ở `src/pbrain/rules.py`, `src/pbrain/onboard.py` (batch loại `rules`, lệnh
`pbrain onboard rules [--write] [--approve-drop ID]`) và `src/pbrain/check.py`. Quy trình nằm ở bước
dành cho batch `rules` trong `src/pbrain/templates/onboard/guide.md`.

## Chỗ lệch
Việc phân loại tính theo từng mục heading. Một mục vừa có quy tắc cần giữ vừa có tri thức nên chuyển
thì sẽ bị giữ nguyên cả mục; người dùng phải tự tách heading rồi chạy plan lại.

Cú pháp `@import` chỉ được đếm một cấp. Trang wiki nhận một mục từ file quy tắc phải liệt kê file đó
trong `sources:` hoặc chứa nguyên câu trích; không đòi câu trích vì wiki có thể viết bằng ngôn ngữ khác.

File quy tắc lồng (`api/CLAUDE.md`) chỉ được Claude Code nạp tự động khi làm việc trong thư mục đó;
agent khác dựa vào dòng link trong khối link.

## Liên quan
- mở rộng: [Onboarding dự án có sẵn bằng subagent rẻ](quyet-dinh-onboard-bang-subagent-re.md)
- phụ thuộc: [Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn](quy-tac-khong-goi-llm-khong-phu-thuoc.md)
