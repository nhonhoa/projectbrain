---
title: Chọn dòng trong bảng có hai phạm vi, visible và filter, dùng HubSelect của hub-ui
type: decision
topic: goi-dung-chung
summary: HubSelect (hub-ui 2.6.0) cho cột checkbox chọn dòng với "chọn tất cả" ở tiêu đề; phạm vi visible chỉ chọn dòng đang hiện, phạm vi filter chọn mọi dòng thỏa bộ lọc (kể cả chưa nạp) qua một endpoint trả danh sách giá trị, để thao tác hàng loạt không sót.
tags: [hub-ui, bang, checkbox, thao-tac-hang-loat, hubgrid]
status: active
trust: requested
verified: 2026-12-20
verified_hash: 507e4455219fe397
covers:
  - packages/hub-ui/hub_ui/static/hub_ui/hub-select.js
  - packages/hub-ui/tests/test_select_js.py
---
## Ý định
Chủ dự án duyệt thiết kế (2026-12-20): bảng có cột checkbox chọn dòng phải có checkbox "chọn tất cả / không
chọn" ở tiêu đề, làm một lần trong gói dùng chung, khai báo bằng thuộc tính `data-*` để Django, Jinja hay HTML
tĩnh đều dùng được. Thay cho `HubDom.selectAll` cũ (gắn cứng id `#bulk-sign-btn`, `#selected-count`, và chỉ
chọn được dòng có trên trang).

- **Hai phạm vi, chọn theo trang** (`data-hub-select-scope`):
  - `visible` (mặc định): chọn các dòng đang hiện, không bị khóa. Dòng nạp thêm sau không tự được chọn; trạng
    thái chính là DOM nên thay `tbody` thì mất vùng chọn.
  - `filter`: chọn MỌI dòng thỏa bộ lọc hiện tại, kể cả dòng chưa nạp (tải dần). Danh sách giá trị lấy từ một
    endpoint do trang khai (`data-hub-select-ids-url`, trả `{"ids": [...], "total": N}`), gọi kèm đúng tham số
    của `HubGrid.params()`. Vùng chọn là `Set` giá trị; dòng nạp sau thuộc Set thì tự được tick.
- **Vì sao có `filter`:** với thao tác hàng loạt khó hoàn tác (ký, xóa), người dùng bấm "chọn tất cả" là tin
  rằng mình đã chọn hết kết quả lọc. Nếu bảng chỉ nạp 50 dòng đầu mà "tất cả" chỉ là 50 dòng đó thì phần còn
  lại bị sót lặng lẽ, và đó là lỗi khó thấy nhất. Trang có thao tác như vậy dùng `filter`; trang chỉ thao tác
  trên những gì đang nhìn thấy thì `visible` đủ và không cần endpoint.
- **Đổi bộ lọc thì xóa vùng chọn** (sự kiện `hubgrid:change`, bỏ qua lần `initial`): vùng chọn mô tả kết quả
  cũ, giữ lại rồi bấm hành động trên bộ lọc mới là nguồn nhầm. Đổi trang hay `after`/`offset` (không phải tham
  số của lưới) không xóa, nên chọn xuyên trang được.
- **Lỗi không đổi gì:** gọi endpoint lỗi thì vùng chọn giữ nguyên và bắn `hub-select:error`; câu trả lời đến
  muộn sau khi bộ lọc đã đổi bị bỏ.
- Số đã chọn ở phạm vi `filter` luôn ghi "(theo bộ lọc)" để người dùng biết vùng chọn vượt ra ngoài các dòng
  đang thấy.

## Thực tế
`hub-select.js` (`HubSelect.get/clear/init`, sự kiện `hub-select:change`, `hub-select:error`), tự khởi tạo khi
DOM sẵn sàng; một `MutationObserver` ở mức trang khởi tạo bảng thêm sau và vẽ lại tiêu đề, thanh hành động, bộ
đếm khi dòng đổi, thay vì gắn bộ nghe lên từng bảng. Không cần CSS: thanh hành động ẩn bằng thuộc tính `hidden`
kèm `display: none` nội tuyến (để lớp `d-flex` không làm nó hiện). Một checkbox "chọn được" khi không bị `hidden`/
`display:none` nội tuyến và, nếu trang có bố cục (chính bảng có hộp hiển thị), nó có hộp (`getClientRects`), nên
bảng và thẻ mobile chung khung, một bên ẩn bằng `d-none` hay media query, không bị đếm hai lần; checkbox cùng giá trị
được giữ đồng bộ và đếm một lần, `resize` (debounce) tính lại. Test: `tests/test_select_js.py` +
`run_select.js` (jsdom, chạy cả `hub-grid.js` thật để kiểm tham số lọc và việc xóa vùng chọn); trang trưng bày
`#sc-select`. Đăng ký ở reuse catalog của repo kiến thức riêng (`HubSelect`).

## Chỗ lệch
- Endpoint danh sách giá trị là việc của trang: nó phải áp đúng bộ lọc của danh sách và trả đủ mọi giá trị, không
  phải một trang. Gói không kiểm được điều này; endpoint lọc thiếu thì "chọn tất cả" sót như cũ.
- Phạm vi `filter` chỉ chọn theo giá trị tại thời điểm bấm: dòng mới khớp bộ lọc sau đó (do dữ liệu đổi) không
  nằm trong vùng chọn.
- jsdom không có bố cục: test giả lập `getClientRects` (class `d-none`); bố cục thật chưa kiểm. Bảng không có hộp
  nào (tab ẩn) thì chỉ xét ẩn nội tuyến.
- Chưa kiểm trên trình duyệt thật, chỉ jsdom; `HubDom.selectAll` / `syncBulkBar` vẫn còn để các trang cũ chạy.

## Liên quan
- phụ thuộc: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
- xem thêm: [Ô lọc chữ/số của HubGrid xóa bằng nút x trong ô](quyet-dinh-hub-grid-nut-x-trong-o-loc.md)
