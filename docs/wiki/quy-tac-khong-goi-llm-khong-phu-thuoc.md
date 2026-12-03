---
title: Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn
type: rule
topic: nguyen-tac
summary: Kết quả tra cứu và kiểm tra phải ổn định, test được, không cần API key hay dịch vụ ngoài.
tags: [stdlib]
status: active
trust: agreed
sources:
  - README.md
  - pyproject.toml
verified: 2026-12-03
---
## Ý định
Không có bước nào gọi LLM khi tra cứu hay sync, nên cùng dữ liệu cho cùng kết quả và test được.
pbrain chỉ cần Python 3.11+ với thư viện chuẩn: không API key, không database server, không dịch vụ ngoài.
"Vừa đủ": không đóng gói thêm thứ gì trừ khi nó giúp đo được.

## Thực tế
`dependencies = []` trong `pyproject.toml`. Tìm kiếm so từ đã bỏ dấu: `src/pbrain/text.py::words`,
dùng trong `src/pbrain/wikisync.py::find`.

## Chỗ lệch
`pbrain check` gọi `ruff` nếu máy có cài; thiếu `ruff` thì bỏ qua bước đó.

## Liên quan
- xem thêm: [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Behavior case: observed mô tả, decided là yêu cầu](quy-tac-case-observed-va-decided.md) (xem thêm)
- được trỏ tới bởi: [Chia việc giữa wiki và agentmemory, báo qua hook khi máy có agentmemory](quyet-dinh-chia-viec-voi-agentmemory.md)
- được trỏ tới bởi: [Giảm tải file quy tắc của agent khi onboard, để lại khối link đọc khi cần](quyet-dinh-giam-tai-file-quy-tac-agent.md) (phụ thuộc)
- được trỏ tới bởi: [Onboarding dự án có sẵn bằng subagent rẻ, kiểm bằng trích dẫn nguyên văn](quyet-dinh-onboard-bang-subagent-re.md) (phụ thuộc)
<!-- /pbrain:refs -->
