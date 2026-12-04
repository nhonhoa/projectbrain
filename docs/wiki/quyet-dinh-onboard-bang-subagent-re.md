---
title: Onboarding dự án có sẵn bằng subagent rẻ, kiểm bằng trích dẫn nguyên văn
type: decision
topic: wiki
summary: pbrain chỉ lập kế hoạch và kiểm tra; subagent rẻ trích ứng viên kèm câu trích, câu trích phải có thật trong nguồn.
tags: [onboard, subagent]
status: active
trust: agreed
covers:
  - src/pbrain/onboard.py::plan
  - src/pbrain/onboard.py::verify_file
  - src/pbrain/templates/onboard/guide.md
  - src/pbrain/doclang.py::detect_language
verified: 2026-12-04
verified_hash: 8e0e962dcebb30e2
---
## Ý định
Chủ dự án yêu cầu: khi cài pbrain lần đầu vào một dự án đã có docs và code, cần có cách quét để tạo
wiki ban đầu. Việc này dùng subagent phù hợp và tiết kiệm. Mục nào còn nghi vấn thì hỏi người dùng:
cho phép model tốt hơn duyệt lại, hoặc người dùng tự duyệt.

Cách chia việc:
- pbrain chỉ làm phần cần chính xác và lặp lại được: liệt kê nguồn, chia batch, kiểm tra kết quả
  (`pbrain onboard plan|status|verify`). Không gọi LLM, theo
  [nguyên tắc không gọi LLM](quy-tac-khong-goi-llm-khong-phu-thuoc.md).
- Việc đọc hiểu do agent làm theo quy trình in ra bởi `pbrain onboard guide`: model rẻ trích ứng
  viên, model trung bình viết trang, model mạnh chỉ dùng cho mục nghi vấn và chỉ khi người dùng
  đồng ý.

Quy trình đi kèm gói pbrain thay vì là một skill cài cho agent (theo đề xuất của chủ dự án). Lý do:
mỗi dự án chỉ onboard khoảng một lần, trong khi tên và mô tả của skill đã cài được nạp vào mọi phiên
ở mọi dự án. Đi kèm gói thì không tốn token lúc không dùng, không phải cài thêm gì trên từng máy, và
luôn khớp với phiên bản pbrain. Prompt của subagent trích xuất cũng do pbrain sinh sẵn
(`pbrain onboard brief <batch>`), nên agent chính không phải tự điền.

Lý do dùng câu trích nguyên văn: model rẻ có thể bịa hoặc tráo nội dung giữa các mục. Một chương trình
kiểm câu trích có trong nguồn là phép kiểm nằm ngoài model, rẻ hơn nhiều so với để model mạnh đọc lại
toàn bộ. Batch nào trượt thì chỉ batch đó được đọc lại bằng model cao hơn một bậc.

Trang sinh ra có `trust: inferred`: tài liệu có sẵn không chứng minh rằng ai đó đã duyệt nội dung.
Chỉ khi người dùng nói tài liệu là spec đã duyệt thì mới dùng `agreed`.

## Thực tế
`src/pbrain/onboard.py`. Kế hoạch và ứng viên nằm trong `.pbrain/onboard/`, thư mục này tự có
`.gitignore`. Quy trình và brief nằm ở `src/pbrain/templates/onboard/`.

Hỏi ngay khi cài (theo yêu cầu của chủ dự án): wizard của `pbrain init` hỏi có tạo wiki từ tài liệu
sẵn có không, khi dự án có tài liệu và wiki còn trống. Mặc định là có; dùng `--onboard` nếu không
chạy wizard. `init` không đọc tài liệu được nên chỉ lập kế hoạch và tạo file đánh dấu
`.pbrain/onboard/pending`. Hook session-start nhắc agent đề xuất onboarding cho tới khi có
`pbrain onboard done`. File quy tắc của agent (CLAUDE.md, AGENTS.md, GEMINI.md) không được tính là
nguồn tài liệu: agent đã đọc chúng ở mọi phiên, và `init` cũng ghi vào chúng. Khi file quy tắc vượt
ngân sách token, nó có batch riêng để giảm tải, theo
[quyết định giảm tải file quy tắc](quyet-dinh-giam-tai-file-quy-tac-agent.md).

Ngôn ngữ của trang (`[wiki] lang`) được `init` đoán từ tài liệu khi tạo `pbrain.toml`
(`src/pbrain/doclang.py`, hiện chỉ nhận tiếng Việt), không tính file quy tắc. Lý do: brief để
subagent rẻ tự đoán ngôn ngữ theo CLAUDE.md, mà file này hay mở đầu bằng hướng dẫn chung tiếng Anh
dù tài liệu dự án viết tiếng Việt.

## Chỗ lệch
Ước lượng token chỉ là số ký tự chia 4, đủ để chia batch nhưng không dùng để tính tiền chính xác.
Ghi chú trong code chỉ được nhận qua các dấu hiệu (`NOTE`, `WHY`, `HACK`, `FIXME`...). Lý do viết
trong comment thường hay trong commit message chưa được quét.

## Liên quan
- phụ thuộc: [Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn](quy-tac-khong-goi-llm-khong-phu-thuoc.md)
