---
name: herdr
description: Cross-pane / cross-workspace messaging between coding agents (claude, agy) running in herdr panes. Giao tiếp giữa các agent (claude, agy...) chạy trong các pane/workspace của herdr — MỘT skill dùng chung cho cả claude và agy. Dùng khi cần nhờ/hỏi agent ở workspace hoặc pane khác (vd "hỏi/nhờ agent bên api", "web hub", "panel bên cạnh", "sibling", "gửi task sang pane wN:pM", "phối hợp giữa project A và B", "cross-workspace"), đọc trạng thái/kết quả của pane khác, chờ agent khác, khởi tạo agent trong pane trống, hoặc xử lý quota/stall của peer.
---

# Herdr — giao tiếp giữa các agent (skill chung cho claude & agy)

Bạn đang chạy trong một pane của herdr. Các pane/workspace khác có agent riêng, mỗi agent là **một
đồng nghiệp độc lập, không chia sẻ context với bạn**. Skill này là giao thức làm việc với họ.

> **Một skill cho cả claude và agy.** Cài cùng một bản vào `~/.claude/skills/herdr/` (claude) và
> `~/.gemini/config/skills/herdr/` (agy). `<SKILL_DIR>` bên dưới là thư mục chứa file này.
