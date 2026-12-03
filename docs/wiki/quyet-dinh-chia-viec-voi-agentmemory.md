---
title: Chia việc giữa wiki và agentmemory, báo qua hook khi máy có agentmemory
type: decision
topic: hooks
summary: Máy có agentmemory thì session-start nhắc agent: tri thức của dự án vào wiki, agentmemory giữ lịch sử phiên và bài học chung; không có thì im lặng.
tags: [agentmemory, session-start]
status: active
trust: agreed
covers:
  - src/pbrain/agentmemory.py::configured
  - src/pbrain/agentmemory.py::HINT
sources:
  - src/pbrain/hooks.py
verified: 2026-12-03
verified_hash: ba6cf55122c7a3ff
---
## Ý định
agentmemory (máy chủ MCP lưu trí nhớ của agent qua các phiên) và wiki pbrain trùng nhau ở một chỗ:
gotcha và quyết định. Hướng dẫn mặc định của agentmemory bảo agent lưu "decision, fix, gotcha,
project convention" vào memory. Nếu agent làm theo trong một dự án có wiki, tri thức của dự án nằm ở
chỗ chỉ một máy đọc được, không đi theo git, không được kiểm DRIFT, rồi cũ dần mà không ai biết.

Quy tắc chia việc:
- Quyết định, quy tắc nghiệp vụ, gotcha của dự án: vào wiki. Wiki có phiên bản cùng code, được kiểm
  khi code đổi, và mọi agent cũng như người đều đọc được.
- agentmemory: lịch sử phiên và bài học đúng ở mọi dự án (thói quen người dùng, công cụ, hệ điều hành).
- Memory gợi lại về dự án này mà còn đúng thì viết thành trang wiki, không lưu lại vào memory.

Nhắc qua hook session-start thay vì qua khối quy tắc trong CLAUDE.md, vì có agentmemory hay không là
chuyện của từng máy và từng agent, còn khối quy tắc được commit vào repo dùng chung. Không có
agentmemory thì hook không in thêm dòng nào: wiki tự đủ, và lời nhắc cài thêm chỉ tốn token. Không có
wiki thì cũng im lặng, vì khi đó không có gì để chia.

Chỉ đọc file cấu hình của agent (Claude Code: `~/.claude.json`, plugin bật trong `settings.json`,
`.mcp.json`; agy: `~/.gemini/config/mcp_config.json`, `settings.json`), không thăm dò mạng hay
tiến trình, theo [nguyên tắc không phụ thuộc](quy-tac-khong-goi-llm-khong-phu-thuoc.md) và
[hook fail-open](quy-tac-hook-fail-open.md). Máy chủ đã cấu hình mà đang tắt vẫn tính là có: agent
vẫn thấy các tool nên vẫn cần quy tắc.

## Thực tế
`src/pbrain/agentmemory.py::configured` nhận dạng theo tên server hoặc lệnh chạy có chữ
`agentmemory`, bỏ qua server có `disabled: true` và plugin đặt `false`.
`src/pbrain/hooks.py::session_start` thêm `HINT` sau các dòng về wiki.

## Chỗ lệch
Khối `agentmemory:start` trong GEMINI.md do agentmemory tự quản vẫn bảo lưu gotcha vào memory. Lời
nhắc của hook cụ thể hơn và đến muộn hơn nên được ưu tiên, nhưng hai chỉ dẫn vẫn cùng tồn tại.

## Liên quan
- phụ thuộc: [Hook fail-open](quy-tac-hook-fail-open.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Đánh số phiên bản và quy trình release](quyet-dinh-phien-ban-va-release.md)
<!-- /pbrain:refs -->
