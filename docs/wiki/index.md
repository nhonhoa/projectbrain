# Mục lục wiki

<!-- pbrain:index: do `pbrain wiki sync` sinh ra từ front matter của từng trang (topic, type, title, summary, tags). Không sửa file này: sửa trang, hoặc `[wiki.topics]` trong pbrain.toml. -->

## Chủ đề

- **Nguyên tắc thiết kế** (7) - pbrain được làm gì, không được làm gì, và viết tri thức ra sao
- **Wiki và đồ thị liên kết** (7) - front matter, index theo chủ đề, khối ref, drift
- **Hook và tự động hoá** (4) - hook của Claude Code, agy và Codex: khi nào chạy, được phép chặn gì
- **Behavior case** (2) - cặp vào/ra của hàm thuần, ghi lại hay quyết định
- **Trang review** (1) - trang web cục bộ cho người duyệt tri thức
- **Gói dùng chung** (13) - gói phát hành cho nhiều dự án: ai đang dùng, bản nào, kiểm hồi quy ở đâu
- **Skill cho agent** (5) - skill dùng chung cho Claude Code, agy và Codex: một nguồn, sinh bản theo agent, cài bằng skillkit

## Nguyên tắc thiết kế

### Quy tắc

- [Không gọi LLM khi tra cứu, chỉ dùng thư viện chuẩn](quy-tac-khong-goi-llm-khong-phu-thuoc.md) - Kết quả tra cứu và kiểm tra phải ổn định, test được, không cần API key hay dịch vụ ngoài. `stdlib`
- [Tri thức công khai và tri thức riêng](quy-tac-tri-thuc-cong-khai-va-rieng.md) - Repo công khai (khai [privacy] public) chỉ chứa thông tin công khai, kể cả trong lịch sử git và message commit; tên và thông tin riêng nằm ở share riêng gắn qua extends trong pbrain.local.toml không commit; pbrain check, hook commit-msg và pbrain privacy scan --history chặn bằng máy. `wiki` `bao-mat` `extends` `cong-khai` `privacy` *(requested)*

### Quyết định

- [Đánh số phiên bản và quy trình release](quyet-dinh-phien-ban-va-release.md) - SemVer; khi còn 0.x thì MINOR cho tính năng hoặc thay đổi phá vỡ, PATCH cho sửa lỗi; chỉ release từ main sạch và xanh, người dùng cài theo tag chứ không theo main. `release` `semver` `version`
- [Dự án tự biết pbrain của mình đã cũ, nhắc lúc mở phiên để agent của dự án tự nâng](quyet-dinh-nhac-nang-pbrain-luc-mo-phien.md) - Bản phát hành cao nhất biết được trên máy lấy từ bản cài không editable đã chạy và tag v* của repo nguồn; session-start của dự án chạy bản cũ hơn in một dòng chỉ cách nâng, agent của dự án đó tự nâng và commit. `release` `nang-cap` `session-start`
- [Gói rule dùng chung đi theo bản pbrain, dự án chọn và nâng khi được nhắc](quyet-dinh-goi-rule-dung-chung.md) - Luật làm việc đã áp dụng tốt được đóng thành gói trong pbrain; dự án chọn gói, lõi nằm thẳng trong file quy tắc, phần còn lại đọc khi cần; cập nhật theo kiểu nhắc rồi nâng; repo riêng bổ sung bằng merge append, dự án ghi đè từng luật có lý do và được báo khi luật cha đổi. `packs` `rules` `claude-md` `release`
- [Tool chỉ ghi phần dẫn xuất, không ghi tri thức](quyet-dinh-tool-chi-ghi-phan-dan-xuat.md) - Tool được sinh index và khối ref; nội dung tri thức do người và agent viết. `index` `ref`
- [Wiki của pbrain viết tiếng Việt](quyet-dinh-wiki-viet-tieng-viet.md) - Người dùng và người đóng góp ban đầu là người Việt, nên trang wiki viết tiếng Việt. `ngon-ngu`

## Wiki và đồ thị liên kết

### Quy tắc

- [Drift đo theo nội dung code, không theo ngày commit](quy-tac-drift-theo-noi-dung.md) - Trang chỉ bị báo lệch khi đúng định nghĩa nó cover thay đổi so với lúc xác nhận. `drift`
- [Khi nào wiki được coi là đã chuyển sang index sinh tự động](quy-tac-wiki-da-chuyen-doi.md) - Index có dấu pbrain:index hoặc pbrain.toml khai chủ đề; còn lại thì sync không đụng. `migrate`
- [Quan hệ cùng code: chỉ ghi vào trang khi trùng đúng hàm](quy-tac-khoi-ref-cung-code.md) - Trùng đúng mục covers hoặc một bên cover cả file thì ghi vào khối ref; khác hàm thì chỉ tra cứu. `ref` `do-thi`

### Quyết định

- [Giảm tải file quy tắc của agent khi onboard, để lại khối link đọc khi cần](quyet-dinh-giam-tai-file-quy-tac-agent.md) - Onboard đo CLAUDE.md, AGENTS.md, GEMINI.md; mục không cần cho mọi task được chuyển ra wiki hoặc file riêng, file quy tắc giữ khối link kèm điều kiện đọc. `onboard` `token` `claude-md`
- [Index sinh từ front matter, chủ đề khai trước](quyet-dinh-index-sinh-tu-front-matter.md) - index.md sinh toàn bộ theo chủ đề rồi loại trang; chủ đề phải khai trong pbrain.toml. `index` `chu-de`
- [Onboarding dự án có sẵn bằng subagent rẻ, kiểm bằng trích dẫn nguyên văn](quyet-dinh-onboard-bang-subagent-re.md) - pbrain chỉ lập kế hoạch và kiểm tra; subagent rẻ trích ứng viên kèm câu trích, câu trích phải có thật trong nguồn. `onboard` `subagent`

### Gotcha

- [Front matter chỉ là một phần nhỏ của YAML](gotcha-front-matter-khong-phai-yaml.md) - Chỉ hỗ trợ key: value và danh sách gạch đầu dòng; dấu thăng đứng sau khoảng trắng bị coi là chú thích. `front-matter` *(inferred)*

## Hook và tự động hoá

### Quy tắc

- [Hook luôn fail-open](quy-tac-hook-fail-open.md) - Lỗi bất kỳ trong hook thì thoát 0 và không chặn; với agy phải in câu trả lời cho đi tiếp, vì im lặng bị coi là từ chối. `hook`

### Quyết định

- [Chia việc giữa wiki và agentmemory, báo qua hook khi máy có agentmemory](quyet-dinh-chia-viec-voi-agentmemory.md) - Máy có agentmemory thì session-start nhắc agent: tri thức của dự án vào wiki, agentmemory giữ lịch sử phiên và bài học chung; không có thì im lặng. `agentmemory` `session-start`

### Tính năng

- [Hook tự chạy wiki sync](tinh-nang-hook-tu-sync-wiki.md) - Sau khi agent ghi trang wiki và khi báo xong, index và khối ref được cập nhật tự động. `hook` `index` `codex`

### Gotcha

- [Hook của agy: báo lại qua overwriteResult, và cwd không đáng tin](gotcha-hook-agy-sau-tool.md) - Hook sau tool của agy chỉ báo lại được bằng cách thay kết quả tool; lệnh hook dùng đường dẫn tương đối hỏng khi cmd có AutoRun đổi thư mục. `agy`

## Behavior case

### Quy tắc

- [Behavior case: observed mô tả, decided là yêu cầu](quy-tac-case-observed-va-decided.md) - Case observed ghi lại hành vi hiện tại; case decided viết tay theo quyết định và không bị ghi đè. `test`

### Gotcha

- [Behavior case cần Python của dự án, pbrain trên PATH không đủ](gotcha-case-can-python-cua-du-an.md) - Case import code dự án (vd Django) nên pbrain phải chạy bằng Python của venv dự án; lệnh pbrain trên PATH crash vì thiếu thư viện. `cases` `venv` `hook` *(inferred)*

## Trang review

### Quy tắc

- [Trang review chỉ chạy cục bộ và không bao giờ push](quy-tac-trang-review-chi-cuc-bo.md) - Máy chủ review kiểm Host, Origin, token cho mọi thao tác ghi; chỉ commit thư mục wiki. `bao-mat`

## Gói dùng chung

### Quy tắc

- [Quy trình thêm hoặc sửa control trong gói dùng chung](quy-trinh-them-sua-control-dung-chung.md) - Sổ tay từng bước để thêm hay sửa control trong gói dùng chung (hub-ui, hub-embed) mà không phải khảo sát lại - tra trước, viết, kiểm, phát hành, đăng ký, cài vào app Django hoặc FastAPI. `hub-ui` `hub-embed` `control` `phat-hanh` `so-tay` *(requested)*

### Quyết định

- [Bản đồ liên kết giữa các hệ thống ở mức dự án, khai tay trong repo tri thức chung](quyet-dinh-so-lien-ket-giao-dien.md) - Để thấy bức tranh chung hệ thống nào dùng hệ thống nào, mỗi liên kết là một dòng trong links.toml của repo tri thức chung; pbrain map in bản đồ và sinh trang web tương tác; không theo dõi tới từng file. `links` `ban-do` `ecosystem` `consumers`
- [Chọn dòng trong bảng có hai phạm vi, visible và filter, dùng HubSelect của hub-ui](quyet-dinh-hub-ui-chon-dong-hai-pham-vi.md) - HubSelect (hub-ui 2.6.0) cho cột checkbox chọn dòng với "chọn tất cả" ở tiêu đề; phạm vi visible chỉ chọn dòng đang hiện, phạm vi filter chọn mọi dòng thỏa bộ lọc (kể cả chưa nạp) qua một endpoint trả danh sách giá trị, để thao tác hàng loạt không sót. `hub-ui` `bang` `checkbox` `thao-tac-hang-loat` `hubgrid` *(requested)*
- [Combobox của hub-ui luôn có mũi tên, ô lọc select của HubGrid dùng chung combobox đó](quyet-dinh-hub-ui-combobox-mui-ten-va-select-cua-grid.md) - Ô gõ-tìm (SearchCombobox.picker, select data-combobox) luôn hiện mũi tên ở mép phải, nút x xóa chọn nằm trước mũi tên; ô lọc select của HubGrid mặc định thành combobox này và có thể tắt bằng selectCombobox:false. `hub-ui` `combobox` `hubgrid` `giao-dien`
- [hub-embed tách lõi không phụ thuộc framework, Django và FastAPI là lớp mỏng bên trên](quyet-dinh-hub-embed-loi-khong-framework.md) - Từ 0.4.0 hub-embed có lõi không Django (token khởi chạy với kho cắm được, xác minh token SSO của bên gọi), Django thành extra giữ nguyên API, FastAPI là adapter chỉ dựng response; phần dùng chung không được viết lại trong từng app. `hub-embed` `iframe` `fastapi` `django` `sso`
- [hub-features là gói riêng, hộp nhiều tính năng dùng chung; phát hành tính năng là sub-app đầu tiên](quyet-dinh-hub-features-phat-hanh-tinh-nang.md) - Cổng phát hành tính năng (dev, pilot, public) và chế độ dev nằm ở gói hub-features chứ không ở hub-ui, vì có model, migration và middleware; hub_features là hộp để thêm các tính năng dùng chung khác. `hub-features` `phat-hanh` `dev-mode` `django` `goi-dung-chung`
- [hub-ui đọc số theo locale dự án khai, không khai thì không đụng vào ô nhập](quyet-dinh-hub-ui-doc-so-theo-locale.md) - Từ hub-ui 2.0.0, quy tắc đọc số (Python và JS giống nhau) chỉ bật khi dự án khai locale; không khai thì ô data-hub-number là ô chữ thường; không bao giờ lấy locale của trình duyệt hay hệ điều hành. `hub-ui` `so` `locale` `hubnumber` `parse-number` *(requested)*
- [Nút và popup gọi máy chủ phải hiện trạng thái chờ, dùng HubBusy của hub-ui](quyet-dinh-hub-ui-trang-thai-cho-cua-nut.md) - Nút bấm và nút xác nhận của popup đang chờ máy chủ hiện spinner, aria-busy và không bấm lặp được, qua HubBusy (hub-ui 2.2.0); form submit chỉ bật khi trang khai data-hub-busy-submit. `hub-ui` `loading` `nut-bam` `popup` `giao-dien` *(requested)*
- [Ô lọc chữ/số của HubGrid xóa bằng nút x trong ô, phễu chỉ hiện khi có phép so sánh](quyet-dinh-hub-grid-nut-x-trong-o-loc.md) - Ô lọc text/number của HubGrid có nút x ở mép phải trong ô để xóa lọc cột đó; nút phễu chỉ hiện khi menu có phép so sánh để chọn, không còn phễu chỉ chứa mỗi "Xóa lọc". `hub-ui` `hubgrid` `bo-loc` `giao-dien`
- [Sổ đăng ký nơi dùng gói chung sinh bằng quét, phần khai tay để ngoài repo](quyet-dinh-so-dang-ky-noi-dung-goi.md) - pbrain consumers quét các dự án đã đăng ký trên máy để biết ai dùng một gói chung, bản nào và kiểm hồi quy ở đâu; chỉ phần quét không thấy mới khai tay, trong file của máy. `consumers` `hoi-quy` `registry`
- [Trạng thái chờ của iframe xử lý một lần trong hub-ui, bằng ảnh nền](quyet-dinh-hub-ui-trang-thai-cho-cua-iframe.md) - Iframe tải chậm hiện "Đang tải…" nhờ HubFrame của hub-ui tự áp cho mọi iframe, bằng ảnh nền của chính iframe, không bọc hay phủ lớp lên nó. `hub-ui` `iframe` `loading` `giao-dien`

### Gotcha

- [Hook xdist trong conftest làm pytest chết khi máy không cài xdist](gotcha-hook-xdist-thieu-optionalhook.md) - pytest_xdist_auto_num_workers phải có optionalhook=True và phụ thuộc test khai một chỗ (extra test), nếu không CI cài thiếu xdist sẽ hỏng cả bộ test. `test-speed` `ci` `pytest`
- [Iframe nhúng cao bằng nội dung nên popup position fixed nằm ở đầu iframe, ngoài màn hình](gotcha-hub-embed-popup-trong-iframe-cao-bang-noi-dung.md) - HubEmbed đặt iframe cao bằng nội dung nên iframe không cuộn, popup fixed bám đầu iframe và lọt khỏi màn hình khi trang cha đã cuộn xuống; từ hub-embed 0.7.0 frame báo hub-embed:modal và host tự cuộn tới popup. `hub-embed` `iframe` `modal` `popup` `postMessage` *(requested)*

## Skill cho agent

### Quy tắc

- [Skill có một nguồn duy nhất, sinh bản theo agent](quy-tac-skill-nguon-duy-nhat.md) - Phần dùng chung viết một lần trong src/, phần khác nhau đặt trong khối agent; bản sinh không sửa tay. `skillkit` `ssot`

### Quyết định

- [Cài skill bằng skillkit, một tool độc lập với pbrain](quyet-dinh-skillkit-doc-lap-voi-pbrain.md) - Việc sinh và cài skill cho agent do skillkit làm; pbrain và skillkit không import nhau. Ngoại lệ - pbrain setup cài skill herdr khi máy có herdr. `skillkit` `cai-dat`
- [Skill herdr chỉ gửi tới pane rảnh của đúng project, không giành pane sender khác đang dùng](quyet-dinh-herdr-chon-pane-dung-project.md) - herdr-comm.ps1 lọc pane theo git top level của project đích (bỏ worktree và repo khác trong cùng workspace), giữ lease khi đang dùng một pane, ưu tiên pane rảnh và còn trống, coi -PaneId là ưu tiên chứ không ép. `herdr` `pane` `worktree` `lease`
- [Skill hướng tới các agent coding phổ biến, port bởi chính agent đó, alias là skill nhỏ](quyet-dinh-skill-ho-tro-agent-pho-bien.md) - Skill trong repo nhắm tới mọi agent coding phổ biến; agent mới được phát hiện trên máy và tự port, test rồi chia sẻ qua git; alias như /sam là một skill nhỏ sinh kèm. `skillkit` `agent` `alias` `port`

### Gotcha

- [agy không nạp skill qua junction](gotcha-agy-khong-nap-junction.md) - Trên Windows agy bỏ qua thư mục skill là junction, nên skillkit cài cho agy bằng bản chép. `agy` `windows` `junction` *(inferred)*
