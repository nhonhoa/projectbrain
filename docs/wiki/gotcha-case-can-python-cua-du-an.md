---
title: Behavior case cần Python của dự án, pbrain trên PATH không đủ
type: gotcha
topic: cases
summary: Case import code dự án (vd Django) nên pbrain phải chạy bằng Python của venv dự án; lệnh pbrain trên PATH crash vì thiếu thư viện.
tags: [cases, venv, hook]
status: active
trust: inferred
verified: 2026-12-04
verified_hash: c086a210eb8da3bd
covers:
  - src/pbrain/cases.py::load_module
  - src/pbrain/templates/pbrain_run.py
  - src/pbrain/pyenv.py::reexec
---
## Ý định
Một máy chỉ cần một bản pbrain trên PATH (`uv tool install`) là mọi dự án dùng được và tự theo bản
mới. Khối quy ước trong file rules dặn agent gõ `pbrain check`.

## Thực tế
`load_module` import module của case (và gọi `django.setup()` khi case khai `django_settings`) bằng
chính interpreter đang chạy pbrain. Bản trên PATH nằm trong môi trường riêng của uv, không có thư
viện của dự án.

Vì vậy `pbrain check` và `pbrain cases` tự chạy lại bằng Python của dự án (`src/pbrain/pyenv.py`,
thứ tự như runner: `PBRAIN_PYTHON`, rồi `venv`/`.venv`/`env`) khi interpreter đó import được pbrain.
Lệnh khác (setup, serve, projects...) không chuyển. Con được đặt `PBRAIN_REEXEC=1` để không lặp;
`PBRAIN_NO_REEXEC=1` tắt việc chuyển. Không có venv nào có pbrain mà case không import được thì mỗi
file case là một dòng `ERROR ... cannot import the code under test`, không còn traceback.

Cách dùng: dự án có case import code thì cài pbrain vào venv và ghim bản trong file phụ thuộc (vd
`pbrain @ git+...@v0.10.0` trong `requirements-dev.txt`); dự án không có case như vậy thì để venv
trống và dùng bản trên PATH.

## Chỗ lệch
- Venv ghim bản cũ thì cả hook lẫn `pbrain check` gõ trần đều chạy bản cũ đó, không theo bản trên
  PATH: nâng bản phải sửa ghim từng dự án (có chủ ý: dự án quyết bản nó dùng).
- Mỗi lần `check`/`cases` chạy từ PATH tốn thêm một lần thử `import pbrain` trong venv (khoảng nửa giây).

## Liên quan
- xem thêm: [Hook luôn fail-open](quy-tac-hook-fail-open.md)
- xem thêm: [Behavior case: observed và decided](quy-tac-case-observed-va-decided.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Sổ đăng ký nơi dùng gói chung sinh bằng quét, phần khai tay để ngoài repo](quyet-dinh-so-dang-ky-noi-dung-goi.md) (phụ thuộc)
<!-- /pbrain:refs -->
