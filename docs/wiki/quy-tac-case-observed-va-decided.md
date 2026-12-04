---
title: Behavior case: observed mô tả, decided là yêu cầu
type: rule
topic: cases
summary: Case observed ghi lại hành vi hiện tại; case decided viết tay theo quyết định và không bị ghi đè.
tags: [test]
status: active
trust: agreed
covers:
  - src/pbrain/cases.py::record
  - src/pbrain/cases.py::check
  - src/pbrain/cases.py::validate
verified: 2026-12-04
verified_hash: 432f89944cf2122c
---
## Ý định
Case giữ hành vi tinh vi (làm tròn, chuẩn hoá chuỗi, giá trị rỗng) dưới dạng dữ liệu, để cài đặt lại
bằng ngôn ngữ khác vẫn kiểm được.

- `observed`: ghi từ code đang chạy, không phải yêu cầu. Sai nghĩa là hành vi đổi ngoài ý muốn: lỗi.
- `decided`: viết tay, trỏ tới trang quyết định, tool không ghi đè. Sai nghĩa là code chưa theo quyết
  định: cảnh báo, hoặc lỗi khi dùng `--strict`.

Muốn đổi hành vi thì ghi quyết định trước rồi chuyển case sang `decided`, không dùng `--refresh` để
làm mất lỗi.

## Thực tế
`src/pbrain/cases.py`: `record`, `check`, `validate`.

## Chỗ lệch
Chỉ dùng cho hàm thuần; chưa có quy ước cho thứ gắn với database, giao diện hay dịch vụ ngoài. Repo
này chưa có file case nào.

## Liên quan
- xem thêm: [Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn](quy-tac-khong-goi-llm-khong-phu-thuoc.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Behavior case cần Python của dự án, pbrain trên PATH không đủ](gotcha-case-can-python-cua-du-an.md) (xem thêm)
<!-- /pbrain:refs -->
