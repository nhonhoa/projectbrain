---
title: hub-embed tách lõi không phụ thuộc framework, Django và FastAPI là lớp mỏng bên trên
type: decision
topic: goi-dung-chung
summary: Từ 0.4.0 hub-embed có lõi không Django (token khởi chạy với kho cắm được, xác minh token SSO của bên gọi), Django thành extra giữ nguyên API, FastAPI là adapter chỉ dựng response; phần dùng chung không được viết lại trong từng app.
tags: [hub-embed, iframe, fastapi, django, sso]
status: active
trust: agreed
verified: 2026-12-07
verified_hash: 98aa0f119b956b6a
covers:
  - packages/hub-embed/hub_embed/core/tokens.py::read_launch_token
  - packages/hub-embed/hub_embed/core/sso.py::verify_caller_claims
  - packages/hub-embed/hub_embed/core/page.py::frame_headers
  - packages/hub-embed/hub_embed/fastapi.py::embed_error_response
---
## Ý định
Chủ dự án quyết (2026-12-04): khi một app FastAPI cũng là bên cung cấp iframe nhúng, phần dùng chung
(token khởi chạy, xác minh token SSO của bên gọi, trang lỗi nhúng được, giao thức postMessage) nằm trong
`hub-embed`, không chép lại vào app. Bản Django phải giữ nguyên API và hành vi.

Cách tách đã chốt:

- **Lõi `hub_embed.core` import được khi không có Django lẫn FastAPI.** Kho payload là protocol
  (`set/get/delete`, từ 0.6.0 thêm `claim`), chữ ký là protocol (`dumps/loads`); app production tự cắm kho DB/Redis,
  `MemoryLaunchStore` chỉ cho test/dev. Bản Django chỉ là một cặp kho/chữ ký (cache Django,
  `django.core.signing`) nên định dạng token cũ không đổi.
- **`consume=True` = token dùng một lần**: app không có session Django đổi token lấy phiên riêng của nó
  ngay ở route khởi chạy, nên token không nên mở lại được. Token sai mode không bị tiêu.
- **Xác minh token của bên gọi không tạo user.** Verifier SDK được truyền vào (đối tượng có `verify`),
  phải tin đúng một client (client của bên gọi), hoặc truyền `caller_client_id`; mơ hồ thì từ chối
  (fail closed). Sau verifier vẫn kiểm lại `azp`. Lỗi bất ngờ của verifier ⇒ `sso_unavailable`, không
  bao giờ cho qua.
- **Một lớp `VerifiedClaims` cho cả hai đường**: giữ trường cũ `(claims, client_code, subject)` của
  Django, thêm thuộc tính `sub/username/azp` cho bên FastAPI, thay vì hai lớp trùng tên.
- **Trang lỗi nhúng FastAPI nhúng thẳng `embed-frame.js`** thay vì trỏ tới đường static: trang lỗi phải
  chạy được cả khi app chưa mount static hoặc mount ở đường khác.
- **Adapter SDK đăng nhập mang tên chung (0.5.0, 2026-12-06)**: `hub_embed.contrib.oidc_sdk` không biết
  tên SDK nào; app khai module token của SDK (`HUB_EMBED_SSO_SDK_TOKENS`) và backend tạo user
  (`HUB_EMBED_SSO_SDK_BACKEND`). Lõi ở gói công khai, cấu hình của từng tổ chức ở dự án hoặc share riêng
  (xem [luật tri thức công khai và riêng](quy-tac-tri-thuc-cong-khai-va-rieng.md)). Thiếu setting thì
  từ chối với `sso_unavailable` và check `hub_embed.W003` cảnh báo lúc khởi động, không đoán.
- **postMessage mở rộng tương thích hai chiều**: `hub-embed:event` và `hub-embed:navigate` là loại mới,
  host cũ bỏ qua; `parentOrigin` tùy chọn để không gửi qua `'*'`.

## Thực tế
`packages/hub-embed/hub_embed/core/` (tokens, sso, page), `hub_embed/fastapi.py`; Django
`hub_embed/tokens.py` và `identity.py` gọi lõi. Test chạy được khi không cài Django (các file test Django
tự skip). Trang lỗi Django (`embed_error.html`) vẫn là template riêng, chưa dùng chung HTML với lõi.

## Chỗ lệch
- Trang lỗi Django và trang lỗi lõi là hai bản HTML; bản lõi có thêm biến thể 503 và phát sự kiện
  `error`. Gộp lại cần đổi template Django, chưa làm vì yêu cầu giữ nguyên hành vi Django.
- Từ 0.6.0 `consume=True` giành token bằng `store.claim()` nguyên tử, chỉ sau khi chữ ký, phiên và mode
  đã đúng (request sai mode không làm cháy token). Còn hở: kho tự viết thiếu `claim()` vẫn đọc rồi xóa
  (phát `NonAtomicConsumeWarning`), `FileBasedCache` có `add()` không nguyên tử (check `hub_embed.W004`),
  LocMem chỉ nguyên tử trong một tiến trình.

## Liên quan
- [Sổ đăng ký nội dung gói](quyet-dinh-so-dang-ky-noi-dung-goi.md)

<!-- pbrain:refs -->
- được trỏ tới bởi: [Iframe nhúng cao bằng nội dung nên popup position fixed nằm ở đầu iframe, ngoài màn hình](gotcha-hub-embed-popup-trong-iframe-cao-bang-noi-dung.md) (xem thêm)
- được trỏ tới bởi: [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md)
<!-- /pbrain:refs -->
