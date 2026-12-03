---
title: Hook sau tool của agy chưa báo lại cho agent
type: gotcha
topic: hooks
summary: Với Antigravity, hook sau tool chỉ chạy sync và trả JSON rỗng; lỗi trang hiện ở hook Stop.
tags: [agy]
status: active
trust: agreed
covers:
  - src/pbrain/hooks.py::_is_agy
verified: 2026-12-03
verified_hash: 5ca51506c652f764
---
## Ý định
Claude Code và agy nên nhận cùng một phản hồi sau khi ghi trang wiki. Chưa làm được vì định dạng trả
lời của agy cho sự kiện sau tool chưa được xác minh; đoán sai định dạng có thể làm hỏng phiên.

## Thực tế
`src/pbrain/hooks.py::post_tool_use` in `{}` khi payload là của agy (nhận diện ở `_is_agy`).

## Chỗ lệch
Chưa xác minh: agy có gửi đúng sự kiện và đúng khoá đường dẫn file cho hook này hay không. Muốn kiểm
chứng, mở `src/pbrain/hooks.py::post_tool_use` và so với payload thật của agy.

## Liên quan
- xem thêm: [Hook luôn fail-open](quy-tac-hook-fail-open.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md) (xem thêm)
<!-- /pbrain:refs -->
