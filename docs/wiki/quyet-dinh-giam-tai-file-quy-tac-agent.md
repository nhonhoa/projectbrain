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
verified: 2026-12-06
verified_hash: 13490c600f48e857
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
- Mặc định là **giữ**. Mục có độ tin thấp được coi như giữ, trừ khi người dùng duyệt từng mục
  (`--approve <id>`).
- Mục bị đề xuất **xoá** phải được người dùng duyệt từng mục.
- Mục chỉ được gỡ khỏi file quy tắc khi câu trích của nó đã có ở đích, để không mất chữ nào.
- Lệnh gỡ mặc định chỉ in diff; khi ghi thì lưu bản sao lưu trước.
- Khối do pbrain quản lý và khối link không bao giờ bị phân loại hay xoá.

Mục gần như chép nguyên từ một file đã có trong repo (ví dụ bộ hướng dẫn chung dán vào đầu
CLAUDE.md, trùng `docs/guideline/...`) không cần chuyển chữ nào: pbrain tự dò trùng khi lập plan
(từ 80% số dòng trở lên), brief ghi rõ file trùng, và subagent chọn hành động `link`. Mục bị gỡ,
khối link trỏ tới file sẵn có. Lý do: lần chạy thử trên một dự án thật, subagent rẻ không biết file
trùng tồn tại nên giữ lại khoảng 1.000 token chép lặp.
Mục `link` qua được `verify` (file đích chứa từ 80% số dòng của mục) được áp dụng kể cả khi
subagent ghi độ tin thấp: phép kiểm bằng code mạnh hơn nghi ngờ của model, và lần chạy thử cho thấy
model rẻ ghi `low` chỉ vì nó không tự đối chiếu file đích. Mục `keep` ghi độ tin sai (ví dụ
`medium`) không bị coi là lỗi, vì giữ là mặc định an toàn và không đáng chạy lại cả batch.

Khi sau các thay đổi file vẫn vượt ngân sách, lệnh in dòng `OVER` kèm hai lối ra: duyệt các mục độ
tin thấp, hoặc chấp nhận kích thước bằng cách nâng `[rules] max_tokens`. Nếu không, cảnh báo của
`pbrain check` sẽ lặp mãi mà người dùng không biết làm gì.

`pbrain check` báo lỗi khi một link trong khối link trỏ tới file không còn tồn tại, ví dụ khi trang
wiki bị đổi tên, vì link hỏng làm agent mất đường tới tri thức đã chuyển. `pbrain check` cũng cảnh báo
khi file quy tắc vượt ngân sách `[rules] max_tokens` (mặc định 2500), để file không phình lại về sau.

Điều này sửa một phần quyết định cũ "file quy tắc không phải nguồn". File quy tắc vẫn không được
*nhân bản* sang wiki như tài liệu thường, vì agent đã đọc nó ở mọi phiên. Nhưng nay nó là đối tượng
để *giảm tải*: nội dung được chuyển đi chứ không sao chép.

## Thực tế
Code nằm ở `src/pbrain/rules.py`, `src/pbrain/onboard.py` (batch loại `rules`, lệnh
`pbrain onboard rules [--write] [--approve ID] [--approve-drop ID]`; dò trùng và hành động `link`
ở `rules.py`, kiểm `link` ở `verify`) và `src/pbrain/check.py`. Quy trình nằm ở bước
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

<!-- pbrain:refs -->
- được trỏ tới bởi: [Gói rule dùng chung đi theo bản pbrain, dự án chọn và nâng khi được nhắc](quyet-dinh-goi-rule-dung-chung.md) (xem thêm)
<!-- /pbrain:refs -->
