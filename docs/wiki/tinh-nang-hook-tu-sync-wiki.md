---
title: Hook tự chạy wiki sync
type: feature
topic: hooks
summary: Sau khi agent ghi trang wiki và khi báo xong, index và khối ref được cập nhật tự động.
tags: [hook, index, codex]
status: active
trust: agreed
covers:
  - src/pbrain/hooks.py::post_tool_use
  - src/pbrain/hooks.py::_post_tool_context
  - src/pbrain/hooks.py::_codex_patch_paths
  - src/pbrain/hooks.py::_run_codex
  - src/pbrain/hooks.py::stop
  - src/pbrain/review.py::run_action
sources:
  - https://learn.chatgpt.com/docs/hooks
verified: 2026-12-07
verified_hash: f4f6ee62f59904d9
---
## Ý định
Chủ dự án yêu cầu: khi wiki thay đổi thì index và các ref liên quan phải được cập nhật tự động bằng
hook, để agent tìm nhanh và đúng.

Các điểm chạy: sau khi agent ghi một trang wiki; khi agent báo xong (bắt cả sửa qua shell hoặc sửa
tay); sau mỗi thao tác trên trang review. Pre-commit chỉ kiểm tra, không tự sửa file đã stage.

## Thực tế
`src/pbrain/hooks.py`: `post_tool_use`, `stop`; `src/pbrain/review.py::run_action`. Đăng ký hook:
`src/pbrain/init.py` (`HOOKS`, `AGY_HOOKS_SPEC`, `_install_codex_hooks`). Codex dùng
`.codex/hooks.json`; sau khi tin cậy dự án, người dùng duyệt từng hook trong `/hooks` hoặc
**Settings > Hooks**. Hook sau `apply_patch` sync một lần cho cả patch và gửi ghi chú qua
`additionalContext` để giữ kết quả gốc của tool.

## Chỗ lệch
Sửa bằng shell (kể cả gọi `exec_command` từ JavaScript) và các đường gọi tool bỏ qua
`PostToolUse` đợi tới hook Stop. Codex chưa chặn
viết lại component trước khi sửa; patch không có cùng dữ liệu vào với guard của Claude Code
và agy. Tích hợp Codex đã được kiểm bằng payload theo tài liệu và lệnh runner.
Với agy, xem trang gotcha liên kết bên dưới.

## Liên quan
- phụ thuộc: [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md)
- xem thêm: [Hook của agy: báo lại qua overwriteResult, và cwd không đáng tin](gotcha-hook-agy-sau-tool.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Hook luôn fail-open](quy-tac-hook-fail-open.md) (thực thi bởi)
- được trỏ tới bởi: [Skill hướng tới các agent coding phổ biến, port bởi chính agent đó, alias là skill nhỏ](quyet-dinh-skill-ho-tro-agent-pho-bien.md)
- được trỏ tới bởi: [Trang review chỉ chạy cục bộ và không bao giờ push](quy-tac-trang-review-chi-cuc-bo.md) (xem thêm)
<!-- /pbrain:refs -->
