---
title: Quy trình thêm hoặc sửa control trong gói dùng chung
type: rule
topic: goi-dung-chung
summary: Sổ tay từng bước để thêm hay sửa control trong gói dùng chung (hub-ui, hub-embed) mà không phải khảo sát lại - tra trước, viết, kiểm, phát hành, đăng ký, cài vào app Django hoặc FastAPI.
tags: [hub-ui, hub-embed, control, phat-hanh, so-tay]
status: active
trust: requested
verified: 2026-12-20
verified_hash: 019277d80cce7437
covers:
  - packages/hub-ui/pyproject.toml
  - packages/hub-ui/tests/test_showcase.py
---
## Ý định
Chủ dự án yêu cầu (2026-12-05): agent nào cũng làm được việc thêm hay sửa control dùng chung bằng
cách đọc trang này, ở bất kỳ máy nào, không phải khảo sát lại repo. Agent phải tự khảo sát một bước
không có ở đây thì ghi bước đó vào trang này trong cùng việc đang làm. Phần riêng của một máy (đường
dẫn bản sao, app nào đang dùng bản nào) ghi ở repo kiến thức riêng, xem
[Tri thức công khai và tri thức riêng](quy-tac-tri-thuc-cong-khai-va-rieng.md).

### 1. Tra trước khi viết
1. Đọc index wiki của dự án và của repo kiến thức riêng (`extends`), rồi chạy
   `pbrain reuse <3-5 từ khóa không dấu>`: control đã có thì dùng hoặc mở rộng, không viết bản thứ hai.
2. `pbrain consumers <gói>`: app nào dùng, ghim bản nào, file nào dùng, lệnh test.
3. Thay đổi giao diện đáng kể (control mới, đổi cách dùng ở nhiều trang): gửi chủ dự án danh sách chỗ
   bị ảnh hưởng và phương án trước khi viết code.

### 2. Nơi đặt code
Gói nằm ở `packages/<gói>` của repo này (public): không tên khách hàng, máy chủ, dự án nội bộ, dữ liệu
thật. Với `hub-ui`:
- `hub_ui/static/hub_ui/`: JS và CSS. `hub-ui.js` gom module nhỏ; control lớn đặt file riêng. Module công
  khai gắn vào `window.<Tên>`.
- `hub-ui.css` chỉ chứa class của gói (`.hub-*`...), màu lấy biến `--hub-*` có giá trị dự phòng;
  `hub-ui-base.css` là diện mạo chung, không bắt buộc.
- `hub_ui/templates/hub_ui/showcase.html`: trang trưng bày mọi control.
- `tests/`: test Python, test JS chạy bằng node (`run_*.js`), chốt chặn trang trưng bày
  (`test_showcase.py`), ca mẫu định dạng số (`number_format_cases.json`) và đọc số
  (`number_parse_cases.json`) phải khớp cả Python lẫn JS.

### 3. Viết control
- JS thuần, không thêm thư viện. Control mà app không dùng Django cũng cần thì không phụ thuộc Django:
  dựng từ thuộc tính `data-*` trên HTML để template Django, Jinja hay HTML tĩnh đều dùng được.
- Icon bằng SVG nhúng: các app dùng thư viện icon khác nhau.
- Chữ giao diện tiếng Việt; số và ngày qua `HubFmt`; không `alert/confirm/prompt` gốc; popup và menu nổi
  gắn vào `body` để khung cuộn không cắt.
- Dữ liệu đưa vào DOM bằng `textContent` hoặc escape, không nối chuỗi vào `innerHTML`.
- Đọc số khi sắp xếp, lọc (HubTable, HubGrid): `data-value`, tham số URL và `setFilter` là số máy (`32.5`,
  `1.234` là số thập phân); chữ hiển thị trong ô và số người dùng gõ đọc theo kiểu Việt Nam (`250.000` là
  250000). Ô hiện số thập phân ba chữ số bằng dấu chấm phải có `data-value`. Dự án khai locale `en-US` thì
  hai dấu đổi vai; xem [đọc số theo locale](quyet-dinh-hub-ui-doc-so-theo-locale.md).
- Logic thuần (tính toán, trạng thái sang tham số URL) export được để test bằng node.

### 4. Kiểm trước khi phát hành
1. Thêm control vào `showcase.html` (khối `#sc-<tên>`, dữ liệu giả) và tên module vào `JS_MODULES`
   của `tests/test_showcase.py`.
2. Test node cho logic, test Python cho template/tag; chạy toàn bộ `pytest` của gói, không sửa test
   của bản đã phát hành.
3. Chụp trang trưng bày trước và sau (`python -m hub_ui.tools.showcase_snap`), so bằng mắt.
   Không có dự án chủ thì viết một script tạm (ngoài repo) `settings.configure` với `hub_ui` và
   `ROOT_URLCONF="hub_ui.urls"` rồi `runserver`; bản "trước" lấy bằng `git archive HEAD packages/hub-ui`.
   Dùng cổng trống do hệ điều hành cấp và kiểm tiêu đề trang trước khi chụp: cổng đã bị app khác giữ thì
   công cụ vẫn chụp trang của app đó mà không báo lỗi.
   Script tạm phải bật context processor `request` (thiếu thì trang là trang lỗi). Công cụ chỉ chụp
   2400px đầu: control nằm thấp hơn thì gọi trình duyệt headless với `--window-size` cao hơn.
   Control phải chạy không cần Bootstrap thì thêm một file HTML tạm (ngoài repo) chỉ nạp `hub-ui.css` và
   `hub-ui.js` qua `file:///`, bật trạng thái bằng script, rồi chụp bằng
   `chrome --headless=new --user-data-dir=<thư mục tạm> --screenshot=...`. Khi Chrome của người dùng đang mở,
   lệnh không có `--user-data-dir` riêng sẽ thoát mà không ra ảnh.
4. Có nơi dùng: chạy test của nơi đó với bản mới và mở thật chức năng bị chạm
   ([Sổ đăng ký nơi dùng gói chung](quyet-dinh-so-dang-ky-noi-dung-goi.md)).

### 5. Phát hành và đăng ký
1. Lên số phiên bản ở `pyproject.toml` và `__version__`, ghi `CHANGELOG.md` (đổi hành vi hay tên là số
   lớn, thêm tùy chọn là số giữa, sửa lỗi là số nhỏ). Đổi luôn số bản mà `tests/test_static_dir.py` kiểm (chỗ duy nhất được sửa
trong test đã phát hành khi lên bản) và tag ghim trong lệnh cài ở README của gói.
2. Commit, gắn tag `<gói>-v<x.y.z>`, push nhánh và tag (repo public: hỏi chủ dự án trước khi push).
3. Ở repo kiến thức riêng: thêm entry vào reuse catalog cho mỗi control mới (`use_when` ghi
   `[package <gói> >= x.y.z, file]`, từ khóa không dấu), cập nhật trang mô tả gói, ghi log; push. App lấy
   về bằng `pbrain sync`.

### 6. Cài vào một app
- Django: `pip install "<gói> @ git+https://github.com/nhonhoa/projectbrain@<gói>-v<x.y.z>#subdirectory=packages/<gói>"`,
  thêm vào `INSTALLED_APPS`, nạp static bằng `{% static %}`.
- Build không có git (image `python:slim`): `python -m pip wheel "<gói> @ git+...@<tag>#subdirectory=packages/<gói>" --no-deps -w vendor/wheels`,
  ghi đường dẫn wheel vào requirements kèm comment dòng nguồn `git+...@<tag>`.
- FastAPI hay app không Django: cài không kèm extra `django`, mount thư mục static của gói
  (`static_dir()` của gói) bằng `StaticFiles` dưới một đường dẫn riêng, rồi nạp `<script>`/`<link>`.
- Nâng bản ở app là commit riêng: test của app qua, đã mở thật các trang dùng control bị đổi.

## Thực tế
- `hub-embed` từ 0.4.0 có lõi không phụ thuộc framework và `hub_embed.core.static_dir()`
  ([quyết định](quyet-dinh-hub-embed-loi-khong-framework.md)).
- `hub-ui` từ 0.5.0 không bắt buộc Django (extra `[django]`), có `hub_ui.static_dir()` và control
  HubGrid/HubDateRange dựng từ `data-*`, dùng được ở app FastAPI + Jinja.

## Chỗ lệch
- `pbrain consumers` không đọc dòng nguồn ghi dạng comment cạnh wheel trong requirements, nên app cài
  bằng wheel bị báo "not pinned". Chưa có cách khai bản gốc thống nhất cho trường hợp này.
- Trang trưng bày `hub-ui` chỉ chạy dưới Django; app FastAPI chưa có trang tương đương.

## Liên quan
- phụ thuộc: [Tri thức công khai và tri thức riêng](quy-tac-tri-thuc-cong-khai-va-rieng.md)
- xem thêm: [Sổ đăng ký nơi dùng gói chung](quyet-dinh-so-dang-ky-noi-dung-goi.md)
- xem thêm: [Phiên bản và phát hành](quyet-dinh-phien-ban-va-release.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Chọn dòng trong bảng có hai phạm vi, visible và filter, dùng HubSelect của hub-ui](quyet-dinh-hub-ui-chon-dong-hai-pham-vi.md) (phụ thuộc)
- được trỏ tới bởi: [Combobox của hub-ui luôn có mũi tên, ô lọc select của HubGrid dùng chung combobox đó](quyet-dinh-hub-ui-combobox-mui-ten-va-select-cua-grid.md)
- được trỏ tới bởi: [hub-features là gói riêng, hộp nhiều tính năng dùng chung; phát hành tính năng là sub-app đầu tiên](quyet-dinh-hub-features-phat-hanh-tinh-nang.md) (xem thêm)
- được trỏ tới bởi: [Iframe nhúng cao bằng nội dung nên popup position fixed nằm ở đầu iframe, ngoài màn hình](gotcha-hub-embed-popup-trong-iframe-cao-bang-noi-dung.md) (xem thêm)
- được trỏ tới bởi: [Nút và popup gọi máy chủ phải hiện trạng thái chờ, dùng HubBusy của hub-ui](quyet-dinh-hub-ui-trang-thai-cho-cua-nut.md) (phụ thuộc)
- được trỏ tới bởi: [Ô lọc chữ/số của HubGrid xóa bằng nút x trong ô, phễu chỉ hiện khi có phép so sánh](quyet-dinh-hub-grid-nut-x-trong-o-loc.md) (xem thêm)
- được trỏ tới bởi: [Trạng thái chờ của iframe xử lý một lần trong hub-ui, bằng ảnh nền](quyet-dinh-hub-ui-trang-thai-cho-cua-iframe.md) (xem thêm)
<!-- /pbrain:refs -->
