# Mục lục wiki

<!-- pbrain:index: do `pbrain wiki sync` sinh ra từ front matter của từng trang (topic, type, title, summary, tags). Không sửa file này: sửa trang, hoặc `[wiki.topics]` trong pbrain.toml. -->

## Chủ đề

- **Nguyên tắc thiết kế** (3) - pbrain được làm gì, không được làm gì, và viết tri thức ra sao
- **Wiki và đồ thị liên kết** (5) - front matter, index theo chủ đề, khối ref, drift
- **Hook và tự động hoá** (3) - hook của Claude Code và agy: khi nào chạy, được phép chặn gì
- **Behavior case** (1) - cặp vào/ra của hàm thuần, ghi lại hay quyết định
- **Trang review** (1) - trang web cục bộ cho người duyệt tri thức

## Nguyên tắc thiết kế

### Quy tắc

- [Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn](quy-tac-khong-goi-llm-khong-phu-thuoc.md) - Kết quả tra cứu và kiểm tra phải ổn định, test được, không cần API key hay dịch vụ ngoài. `stdlib`

### Quyết định

- [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md) - Tool được sinh index và khối ref; nội dung tri thức do người và agent viết. `index` `ref`
- [Wiki của pbrain viết tiếng Việt](quyet-dinh-wiki-viet-tieng-viet.md) - Người dùng và người đóng góp ban đầu là người Việt, nên trang wiki viết tiếng Việt. `ngon-ngu`

## Wiki và đồ thị liên kết

### Quy tắc

- [Drift đo theo nội dung code, không theo ngày commit](quy-tac-drift-theo-noi-dung.md) - Trang chỉ bị báo lệch khi đúng định nghĩa nó cover thay đổi so với lúc xác nhận. `drift`
- [Khi nào wiki được coi là đã chuyển sang index sinh tự động](quy-tac-wiki-da-chuyen-doi.md) - Index có dấu pbrain:index hoặc pbrain.toml khai chủ đề; còn lại thì sync không đụng. `migrate`
- [Quan hệ cùng code: chỉ ghi vào trang khi trùng đúng hàm](quy-tac-khoi-ref-cung-code.md) - Trùng đúng mục covers hoặc một bên cover cả file thì ghi vào khối ref; khác hàm thì chỉ tra cứu. `ref` `do-thi`

### Quyết định

- [Index sinh từ front matter, chủ đề khai trước](quyet-dinh-index-sinh-tu-front-matter.md) - index.md sinh toàn bộ theo chủ đề rồi loại trang; chủ đề phải khai trong pbrain.toml. `index` `chu-de`

### Gotcha

- [Front matter chỉ là một phần nhỏ của YAML](gotcha-front-matter-khong-phai-yaml.md) - Chỉ hỗ trợ key: value và danh sách gạch đầu dòng; dấu thăng đứng sau khoảng trắng bị coi là chú thích. `front-matter` *(inferred)*

## Hook và tự động hoá

### Quy tắc

- [Hook luôn fail-open](quy-tac-hook-fail-open.md) - Lỗi bất kỳ trong hook thì thoát 0 và im lặng; hook hỏng không bao giờ chặn việc thật. `hook`

### Tính năng

- [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md) - Sau khi agent ghi trang wiki và khi báo xong, index và khối ref được cập nhật tự động. `hook` `index`

### Gotcha

- [Hook sau tool của agy chưa báo lại cho agent](gotcha-hook-agy-sau-tool.md) - Với Antigravity, hook sau tool chỉ chạy sync và trả JSON rỗng; lỗi trang hiện ở hook Stop. `agy`

## Behavior case

### Quy tắc

- [Behavior case: observed mô tả, decided là yêu cầu](quy-tac-case-observed-va-decided.md) - Case observed ghi lại hành vi hiện tại; case decided viết tay theo quyết định và không bị ghi đè. `test`

## Trang review

### Quy tắc

- [Trang review chỉ chạy cục bộ và không bao giờ push](quy-tac-trang-review-chi-cuc-bo.md) - Máy chủ review kiểm Host, Origin, token cho mọi thao tác ghi; chỉ commit thư mục wiki. `bao-mat`
