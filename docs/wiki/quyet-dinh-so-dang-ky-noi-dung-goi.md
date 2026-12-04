---
title: Sổ đăng ký nơi dùng gói chung sinh bằng quét, phần khai tay để ngoài repo
type: decision
topic: goi-dung-chung
summary: pbrain consumers quét các dự án đã đăng ký trên máy để biết ai dùng một gói chung, bản nào và kiểm hồi quy ở đâu; chỉ phần quét không thấy mới khai tay, trong file của máy.
tags: [consumers, hoi-quy, registry]
status: active
trust: agreed
verified: 2026-12-04
verified_hash: c2913e3d5af313f0
covers:
  - src/pbrain/consumers.py::scan
  - src/pbrain/consumers.py::check_warnings
  - src/pbrain/consumers.py::usages
---
## Ý định
Chủ dự án yêu cầu: khi sửa một phần dùng chung (gói UI, gói nhúng, SDK, control trong reuse catalog)
phải biết ngay nơi nào đang dùng để kiểm hồi quy. Danh sách đó phải sinh bằng quét, vì danh sách ghi
tay sẽ lỗi thời ngay lần ghim bản tiếp theo.

- Nguồn là danh bạ dự án của máy (`~/.pbrain/projects.json`). Với mỗi dự án: bản ghim trong
  `requirements*.txt` và `pyproject.toml` (tag, commit, path), bản cài thật trong venv (đọc
  `dist-info`, không gọi pip), và nơi tham chiếu trong file git quản lý (import, đường dẫn static và
  template, mục `INSTALLED_APPS`).
- Bản mới nhất lấy từ `pyproject.toml` nguồn của gói nếu repo nguồn cũng đã đăng ký.
- Chỉ khai tay phần quét không thấy (dùng qua HTTP API, máy khác, repo chưa đăng ký), ghi ở
  `~/.pbrain/consumers.toml`. File này ở máy, không ở repo: repo nguồn có thể công khai, còn tên nơi
  dùng là thông tin riêng.
- `pbrain check` ở repo phát hành chỉ **cảnh báo** khi thư mục của một gói đổi, kèm danh sách nơi
  dùng; không bao giờ chặn commit, và không quét gì khi không có gói nào đổi.

## Thực tế
`src/pbrain/consumers.py`, lệnh `pbrain consumers [GÓI ...] [--json]`. Lệnh test của nơi dùng lấy từ
khoá `test` trong `pbrain.toml` của dự án đó, không có thì đoán (`pytest`, `python manage.py test`)
và ghi rõ là đoán.

## Chỗ lệch
- Tên import lấy từ `top_level.txt`/`RECORD` của bản cài, hoặc từ cây nguồn; thư mục `tests`, `docs`,
  `examples`... có `__init__.py` bị loại, vì một gói `tests` sẽ khớp nhầm `from tests import` của mọi
  dự án (đã gặp khi chạy thật).
- Chỉ thấy dự án trên máy này đã đăng ký. Control trong reuse catalog chưa được nối: hiện chỉ theo
  dõi theo gói Python.
- Ở chính repo pbrain, mọi lần đổi `src/pbrain` đều kèm một dòng cảnh báo nơi dùng pbrain; đây là hành
  vi đúng nhưng hơi ồn.

## Liên quan
- phụ thuộc: [Behavior case cần Python của dự án](gotcha-case-can-python-cua-du-an.md)
