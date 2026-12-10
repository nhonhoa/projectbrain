---
title: Hook xdist trong conftest làm pytest chết khi máy không cài xdist
type: gotcha
topic: goi-dung-chung
summary: pytest_xdist_auto_num_workers phải có optionalhook=True và phụ thuộc test khai một chỗ (extra test), nếu không CI cài thiếu xdist sẽ hỏng cả bộ test.
tags: [test-speed, ci, pytest]
status: active
trust: agreed
covers:
  - src/pbrain/check.py::_xdist_hooks
sources:
  - src/pbrain/templates/packs/test-speed.md
  - .github/workflows/ci.yml
verified: 2026-12-10
verified_hash: 36fc07c1782f8df6
---
## Ý định
Gói `test-speed` bảo dự án viết hook `pytest_xdist_auto_num_workers` trong conftest gốc. Hook phải vô hại
ở nơi không có xdist, và CI phải cài đúng bộ phụ thuộc test như máy dev.

## Thực tế
Hook khai không có `@pytest.hookimpl(optionalhook=True)` thì pytest kiểm hook lúc nạp conftest và dừng với
`PluginValidationError: unknown hook 'pytest_xdist_auto_num_workers'` ở môi trường chưa cài xdist. Repo này
bị đúng lỗi đó: workflow CI và Release cài tay `pytest ruff` thiếu xdist nên đỏ liên tục từ lúc áp gói;
v0.18.2 và v0.19.0 chỉ có tag git, không có GitHub Release.

Cách chữa: hook có `optionalhook=True`; xdist nằm trong extra `test` của file khai phụ thuộc, CI và máy dev
cùng `pip install -e ".[test]"`, không liệt kê tay ở hai nơi. `pbrain check` báo lỗi conftest có hook
`pytest_xdist_*` thiếu `optionalhook=True`. Dự án dùng gói cần `pbrain packs sync` để nhận luật mới.

## Chỗ lệch
- Kiểm tra chỉ soi dòng decorator ngay trên `def`; hook đăng ký theo cách khác (plugin class) không bị bắt.
- Chưa có kiểm tra CI cài thiếu extra `test`.

## Liên quan
- [Gói rule dùng chung](quyet-dinh-goi-rule-dung-chung.md)
