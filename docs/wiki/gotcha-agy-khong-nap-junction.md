---
title: agy không nạp skill qua junction
type: gotcha
topic: skills
summary: Trên Windows agy bỏ qua thư mục skill là junction, nên skillkit cài cho agy bằng bản chép.
tags: [agy, windows, junction]
status: active
trust: inferred
covers:
  - packages/skillkit/skillkit/config.py
  - packages/skillkit/skillkit/install.py::refresh_copies
sources:
  - plugins/skills/herdr/src/SKILL.md
verified: 2026-12-03
verified_hash: a3c9cacd1466c438
---
## Ý định
Mọi agent nên đọc thẳng bản skill trong repo, để sửa một chỗ là có hiệu lực ngay. Với Claude Code thì
làm được bằng junction hoặc symlink. Với agy thì chưa.

## Thực tế
agy là chương trình Go. Trên Windows nó không nạp skill nằm trong thư mục là junction. Ghi chú này lấy
từ bản herdr đã cài trước đây trên máy của chủ dự án, nơi bản cho agy dùng thư mục thật với các file
hard link. Hard link không qua được ổ khác (repo có thể nằm ở ổ khác với `~`). Vì vậy registry của
skillkit đặt `agy` ở chế độ `copy`. `skillkit build` cập nhật lại các bản chép có file `.skillkit.json`
trỏ về bản sinh. `skillkit status` báo `copy-stale` khi bản chép đã cũ.

## Chỗ lệch
Chưa tự kiểm lại hành vi này trên agy bản mới, nên trang để `trust: inferred`. Nếu agy nạp được
junction thì đổi `mode` của agy thành `link` trong `skillkit.toml`, không cần sửa code.

## Liên quan
- xem thêm: [Cài skill bằng skillkit, một tool độc lập với pbrain](quyet-dinh-skillkit-doc-lap-voi-pbrain.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Skill hướng tới các agent coding phổ biến, port bởi chính agent đó, alias là skill nhỏ](quyet-dinh-skill-ho-tro-agent-pho-bien.md) (xem thêm)
- cùng code: [Skill có một nguồn duy nhất, sinh bản theo agent](quy-tac-skill-nguon-duy-nhat.md) (`packages/skillkit/skillkit/config.py`)
<!-- /pbrain:refs -->
