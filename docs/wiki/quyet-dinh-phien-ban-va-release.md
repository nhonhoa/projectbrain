---
title: Đánh số phiên bản và quy trình release
type: decision
topic: nguyen-tac
summary: SemVer; khi còn 0.x thì MINOR cho tính năng hoặc thay đổi phá vỡ, PATCH cho sửa lỗi; chỉ release từ main sạch và xanh, người dùng cài theo tag chứ không theo main.
tags: [release, semver, version]
status: active
trust: agreed
covers:
  - src/pbrain/scan.py::STATE_VERSION
  - src/pbrain/reuse/store.py::SCHEMA_VERSION
sources:
  - pyproject.toml
  - .github/workflows/release.yml
verified: 2026-12-03
---
## Ý định
Người dùng cài pbrain từ GitHub và chạy nó trong repo của họ, nên cần một mốc để biết bản nào ổn và
nâng cấp có phá gì không. Quy ước:

- Theo SemVer. Khi còn 0.x: MINOR cho tính năng mới hoặc thay đổi phá vỡ, PATCH cho sửa lỗi.
- Với pbrain, "phá vỡ" gồm: lệnh hoặc cờ CLI, định dạng front matter và SCHEMA của wiki,
  `STATE_VERSION` ở `src/pbrain/scan.py`, `SCHEMA_VERSION` ở `src/pbrain/reuse/store.py`, và cách
  hook được cài vào repo. Đổi một trong các thứ này thì tăng MINOR và ghi rõ trong CHANGELOG.
- 1.0.0 khi CLI, cấu hình và định dạng wiki được cam kết ổn định; từ đó phá vỡ mới đòi MAJOR.
- Chỉ release từ `main` sạch và xanh (ruff, pytest, `pbrain check`).
- Người dùng cài theo tag, không theo `main`; `main` là nhánh phát triển.
- Phiên bản nằm ở hai nơi (`pyproject.toml` và `src/pbrain/__init__.py`), workflow release chặn
  nếu hai nơi không khớp với tag.
- Tag `hub-ui-v*` là chuỗi phiên bản riêng của gói hub-ui, không dính tới chuỗi `v*` này; tương tự `hub-features-v*` cho gói hub-features.

## Thực tế
Đẩy tag `v*` kích hoạt `.github/workflows/release.yml`: lint, test, kiểm tag khớp hai nơi, build, rồi
tạo GitHub Release với ghi chú lấy từ mục tương ứng trong CHANGELOG. Tag có dấu `-` (ví dụ
`v0.8.0-rc1`) thành bản tiền phát hành. Các bước làm tay nằm ở mục Releasing trong README.

## Chỗ lệch
- 0.5.0 chưa từng được tag.
- 0.7.0 được tag bù trên commit e5c33db (commit nâng số lên 0.7.0); các commit sau đó tới bản
  release kế tiếp ra thành 0.8.0.
- Tag cũ (trước 0.7.0) chỉ là tag git, chưa có trang GitHub Release đi kèm.
- Tag `v0.12.0` được đẩy khi một test hỏng (formatter gộp chuỗi trong test), workflow release thất bại
  nên không có GitHub Release; 0.12.1 là cùng tính năng. Tag không bị xoá hay đẩy lại vì repo công khai.
- Danh sách "phá vỡ" ở trên là quy ước, chưa có kiểm tra tự động nào bắt việc đổi `STATE_VERSION`
  hay `SCHEMA_VERSION` mà quên tăng MINOR.

## Liên quan
- [Chia việc giữa wiki và agentmemory](quyet-dinh-chia-viec-voi-agentmemory.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Dự án tự biết pbrain của mình đã cũ, nhắc lúc mở phiên để agent của dự án tự nâng](quyet-dinh-nhac-nang-pbrain-luc-mo-phien.md) (phụ thuộc)
- được trỏ tới bởi: [hub-features là gói riêng, hộp nhiều tính năng dùng chung; phát hành tính năng là sub-app đầu tiên](quyet-dinh-hub-features-phat-hanh-tinh-nang.md) (xem thêm)
- được trỏ tới bởi: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md) (xem thêm)
<!-- /pbrain:refs -->
