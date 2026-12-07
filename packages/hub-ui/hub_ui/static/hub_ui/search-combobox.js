/*
SearchCombobox — ô gõ-tìm có danh sách gợi ý (nạp MỘT lần mỗi trang, sau hub-ui.js).

Ô input gõ-tìm có dropdown gợi ý, hỗ trợ tiếng Việt KHÔNG DẤU (client-side strip dấu,
server-side đã dùng collation AI), điều hướng bàn phím (↑ ↓ Enter Esc).

Nguồn dữ liệu gồm hai lớp, dùng riêng hoặc ghép:
  1. Danh sách TRONG BỘ NHỚ (localItems | preloadItems): bấm/focus vào ô là xổ ra, gõ là lọc
     tại chỗ (không dấu) — nhanh, không gọi server. Dành cho danh sách ít.
  2. Tìm LIVE trên server (fetchItems): chạy khi gõ đủ minChars, kết quả BƠM THÊM vào sau các
     mục trong bộ nhớ (bỏ trùng theo value). Dành cho danh mục lớn.

Cách dùng gọn nhất — nguồn đã đăng ký theo tên (SearchCombobox.register) + khai ô cần điền:
  SearchCombobox.attach(inputEl, {
    source: "item",                                       // tên đã đăng ký bằng SearchCombobox.register
    fill: { code: "#itemCode", name: hiddenNameEl },  // {khóa trong item.data: ô đích}
  })
Nguồn dùng lại: SearchCombobox.register("ten", {preloadItems, fetchItems, ...}) một lần,
hoặc SearchCombobox.fromApi({url, params, listKey, toItem}) để dựng hàm lấy dữ liệu từ API JSON.

API đầy đủ:
  SearchCombobox.attach(inputEl, {
    source: "ten",           // (tùy chọn) nguồn đã đăng ký; các option dưới đây ghi đè lên nó
    localItems: () => [{value, label, sub?, data?}, ...],   // mảng có sẵn trên trang (gọi lại mỗi lần tìm)
                             // label / sub (và createItem.label) hiện như CHỮ thuần, không hiểu HTML
    preloadItems: async () => [items],                       // nạp MỘT lần rồi giữ trong bộ nhớ
    fetchItems: async (q) => [items],                        // tìm live, bơm thêm vào danh sách
    minChars: 2,             // số ký tự tối thiểu để tìm live (không áp cho danh sách trong bộ nhớ)
    maxItems: 30,            // (alias: maxOptions) số gợi ý tối đa được vẽ
    fill: {key: el|selector},// chọn → el.value = item.data[key]; gõ lại/xóa → el.value = ""
    inputValue: (item) => "",// (tùy chọn) chữ điền vào Ô khi chọn; mặc định item.label. Ô lọc gửi
                             // mã lên server dùng: inputValue: (it) => it.value
    onSelect: (item) => {},  // chọn một gợi ý (chạy SAU fill)
    onClear: () => {},       // ô bị xóa trống / gõ lại (mất lựa chọn cũ)
    onFreeText: (text) => {},// (tùy chọn) blur với text không khớp gợi ý nào
    multiSeparators: /[;,+]/,// (tùy chọn) ô NHIỀU giá trị: chỉ tìm/thay đoạn sau dấu phân
                             // cách cuối cùng, các đoạn đã gõ giữ nguyên. Tên không có
                             // trong danh mục vẫn gõ tay được (không có onClear/onFreeText).
    createItem: {            // (tùy chọn) dòng "➕ thêm mới" ở CUỐI danh sách gợi ý — chỉ hiện
                             // khi đang gõ và chưa có gợi ý nào trùng khít.
      label: (q) => `➕ Thêm "${q}"`,
      onCreate: (q, insert) => {},   // insert(label) điền kết quả vừa tạo vào ô (hiểu nhiều giá trị)
    },
  })
  SearchCombobox.picker({...option của attach, input?, value, onChange(value, item), placeholder,
                         className, title, labelOf(value), required}) → {el, input, value, set(value)}
      Ô chọn MỘT giá trị thay <select> dài (giữ giá trị như select, gõ-tìm như attach). Ô không
      required có nút (x) bên phải khi đang có giá trị: bấm là về rỗng + onChange(""). el = khung bọc.
  <select data-combobox> — tự thành picker (SearchCombobox.enhance), <select> gốc ẩn nhưng giữ giá trị.
      Tạo mới tự do (thay TomSelect create): create: true | {label: (q) => "..."} và (tùy chọn)
      onCreate(text) → value | {value, label} | Promise (null/false = hủy). Không có onCreate thì chính
      chữ gõ là giá trị. Dòng "➕ Thêm ..." hiện cuối danh sách khi chưa có gợi ý trùng khít.
      Trả thêm configure({required?, placeholder?}) để đổi sau khi tạo.
  <select data-combobox> — thêm data-max-options="N", data-create (chữ gõ → option mới được chọn).
  SearchCombobox.refresh(selectEl) — đọc lại option/placeholder/required/disabled của select đã enhance
      (cũng tự chạy qua MutationObserver khi option đổi, và khi form reset); chưa enhance thì enhance.
  SearchCombobox.stripVN(text) — bỏ dấu tiếng Việt, lowercase (dùng chung khi cần).
*/
window.SearchCombobox = (function () {
    // HubFmt (hub-ui.js) khi có; không có thì tự bỏ dấu để combobox dùng được một mình.
    const stripVN = (s) => (window.HubFmt && window.HubFmt.stripVN ? window.HubFmt.stripVN(s)
        : String(s == null ? "" : s).normalize("NFD").replace(/[̀-ͯ]/g, "")
            .replace(/đ/g, "d").replace(/Đ/g, "D").toLowerCase());
    // Icon SVG nhúng (không phụ thuộc font icon của app).
    const svg = (inner) => `<svg viewBox="0 0 16 16" width="1em" height="1em" fill="currentColor" aria-hidden="true" focusable="false">${inner}</svg>`;
    const ICON_CLEAR = svg('<path d="M8 1a7 7 0 1 0 0 14A7 7 0 0 0 8 1zm2.8 3.5L12 5.7 9.2 8.5 12 11.3l-1.2 1.2L8 9.7l-2.8 2.8L4 11.3l2.8-2.8L4 5.7l1.2-1.2L8 7.3z"/>');
    const ICON_DOWN = svg('<path d="M2.6 5.4 8 10.8l5.4-5.4-1.1-1.1L8 8.6 3.7 4.3z"/>');
    let UID = 0;

    // Nguồn dùng lại theo tên ("concept"): attach(input, {source: "ten"}) lấy sẵn cách nạp dữ liệu.
    const SOURCES = {};
    // Gọi fn đúng một lần rồi dùng lại kết quả; lỗi thì lần sau thử lại.
    function once(fn) {
        let pending = null;
        return () => pending || (pending = Promise.resolve().then(fn).catch((e) => { pending = null; throw e; }));
    }
    function register(name, def) {
        SOURCES[name] = Object.assign({}, def, def.preloadItems ? { preloadItems: once(def.preloadItems) } : null);
    }
    // Hàm lấy mục từ API JSON: GET url?{params}&q= → data[listKey].map(toItem).
    // queryParam: tên tham số tìm kiếm khi API không dùng "q"; bỏ listKey khi API trả thẳng một mảng.
    function fromApi(cfg) {
        return async (q) => {
            const data = await HubApi.get(cfg.url, Object.assign({}, cfg.params, { [cfg.queryParam || "q"]: q }));
            const list = cfg.listKey ? (data && data[cfg.listKey]) : data;
            return (Array.isArray(list) ? list : []).map(cfg.toItem);
        };
    }

    function attach(input, opts) {
        opts = opts || {};
        if (opts.source && !SOURCES[opts.source]) throw new Error(`SearchCombobox: chưa đăng ký nguồn "${opts.source}"`);
        const src = SOURCES[opts.source] || {};
        opts = Object.assign({}, src, opts);
        const minChars = opts.minChars ?? (opts.fetchItems ? 2 : 0);
        const maxItems = opts.maxOptions || opts.maxItems || 30;   // maxOptions: tên giống TomSelect
        // Danh sách trong bộ nhớ: mảng của trang (localItems) hoặc nạp một lần (preloadItems).
        const preload = opts.preloadItems
            && (opts.preloadItems === src.preloadItems ? opts.preloadItems : once(opts.preloadItems));
        const hasMemory = !!(opts.localItems || preload);
        let preloaded = [];
        function memoryNow() { return (opts.localItems ? opts.localItems() : preloaded) || []; }
        async function memoryItems() {
            // Nạp sẵn lỗi (mất mạng, thiếu quyền) thì coi như danh sách rỗng — tìm live vẫn chạy.
            if (preload) preloaded = await preload().catch(() => []);
            return memoryNow();
        }
        const fillTargets = Object.entries(opts.fill || {})
            .map(([key, el]) => [key, typeof el === "string" ? document.querySelector(el) : el])
            .filter(([, el]) => el);
        function fill(data) {
            fillTargets.forEach(([key, el]) => { el.value = data ? (data[key] ?? "") : ""; });
        }
        // Chữ điền vào ô khi chọn một mục: mặc định là nhãn; inputValue dành cho ô phải nhận giá
        // trị khác nhãn (vd ô lọc gửi MÃ lên server).
        const textOf = (it) => String(opts.inputValue ? opts.inputValue(it) : it.label);

        // Dropdown gắn vào body với position:fixed theo vị trí input → không bị
        // overflow của bảng/modal cắt mất (vd .table-responsive)
        const box = document.createElement("div");
        box.className = "list-group shadow sc-dropdown";   // Bootstrap + lớp riêng (trang không có Bootstrap)
        box.style.cssText = "position:fixed; z-index:3000; max-height:240px; overflow-y:auto; display:none; font-size:0.85rem;";

        function place() {
            const r = input.getBoundingClientRect();
            box.style.left = `${r.left}px`;
            box.style.width = `${Math.max(r.width, 260)}px`;
            // Ô sát đáy màn hình (vd chọn số dòng/trang ở thanh phân trang): thiếu chỗ bên dưới
            // mà bên trên rộng hơn thì mở danh sách lên trên ô.
            const h = box.offsetHeight, below = window.innerHeight - r.bottom;
            box.style.top = `${h > below && r.top > below ? Math.max(0, r.top - h) : r.bottom}px`;
        }
        window.addEventListener("scroll", () => { if (box.style.display !== "none") place(); }, true);
        window.addEventListener("resize", () => { if (box.style.display !== "none") place(); });

        let items = [];
        let active = -1;
        let timeout = null;
        let liveTimeout = null;
        let seq = 0;            // lượt tìm mới nhất — kết quả của lượt cũ về trễ thì bỏ
        let typed = false;      // người dùng có gõ từ lần chọn gần nhất không (blur chỉ xử lý khi có)
        let lastFreeText = null;
        // Nhãn đang được chọn (hoặc giá trị có sẵn khi gắn) — blur với text này KHÔNG phải gõ tự do
        let selectedLabel = input.value.trim();
        // Ô nhiều giá trị: mọi thao tác tìm/chọn chỉ đụng tới đoạn sau dấu phân cách cuối.
        const multi = opts.multiSeparators || null;
        const sep = multi ? new RegExp(multi.source) : null;   // bỏ cờ /g để .test() không giữ trạng thái
        function segmentStart() {
            if (!sep) return 0;
            for (let i = input.value.length - 1; i >= 0; i--) {
                if (sep.test(input.value[i])) return i + 1;
            }
            return 0;
        }
        function currentQuery() {
            return multi ? input.value.slice(segmentStart()).trim() : input.value.trim();
        }

        // Hộp gợi ý chỉ nằm trong body lúc đang mở: trang dựng lại DOM liên tục (tạo ô mới mỗi lần
        // render) không để lại hộp mồ côi.
        function hide() { box.style.display = "none"; box.remove(); active = -1; input.setAttribute("aria-expanded", "false"); }
        const isOpen = () => box.isConnected && box.style.display !== "none";
        // Chuẩn ARIA combobox: ô là combobox, hộp gợi ý là listbox, từng dòng là option.
        const listId = `sc-list-${++UID}`;
        box.id = listId;
        box.setAttribute("role", "listbox");
        input.setAttribute("role", "combobox");
        input.setAttribute("aria-autocomplete", "list");
        input.setAttribute("aria-haspopup", "listbox");
        input.setAttribute("aria-controls", listId);
        input.setAttribute("aria-expanded", "false");

        // Dòng "➕ thêm mới" — bỏ qua khi chưa gõ gì hoặc đã có gợi ý trùng khít nhãn.
        function createRow(q, found) {
            const cfg = opts.createItem;
            if (!cfg || !q) return null;
            if (found.some(it => stripVN(it.label) === stripVN(q))) return null;
            return {
                __create: true,
                query: q,
                label: typeof cfg.label === "function" ? cfg.label(q) : (cfg.label || `➕ Thêm "${q}"`),
            };
        }

        function renderList() {
            if (!items.length) { hide(); return; }
            // label / sub là CHỮ (option của <select>, dữ liệu server, chữ người dùng gõ): không ghép vào HTML.
            box.textContent = "";
            items.forEach((it, i) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.setAttribute("role", "option");
                btn.setAttribute("aria-selected", String(i === active));
                btn.className = `list-group-item list-group-item-action py-1 sc-item ${i === active ? 'active is-active' : ''} ${it.__create ? 'fw-semibold text-primary border-top is-create' : ''}`;
                btn.dataset.idx = i;
                btn.append(String(it.label));
                if (it.sub) {
                    const sub = document.createElement("div");
                    sub.className = `small sc-sub ${i === active ? '' : 'text-muted'}`;
                    sub.textContent = it.sub;
                    btn.appendChild(sub);
                }
                box.appendChild(btn);
            });
            if (!box.isConnected) document.body.appendChild(box);
            box.style.display = "";
            input.setAttribute("aria-expanded", "true");
            place();                                  // sau khi hiện mới đo được chiều cao để chọn mở lên/xuống
            box.querySelectorAll("button").forEach(btn => {
                btn.addEventListener("mousedown", (e) => {
                    e.preventDefault();
                    select(Number(btn.dataset.idx));
                });
            });
        }

        // Điền một nhãn vào ô: ô nhiều giá trị chỉ thay đoạn đang gõ, ô thường thay cả ô.
        function applyValue(label) {
            if (multi) {
                const head = input.value.slice(0, segmentStart());
                input.value = (head ? head + " " : "") + label;
                input.dispatchEvent(new Event("change", { bubbles: true }));
                return;
            }
            input.value = label;
            selectedLabel = label;
            lastFreeText = null;
        }

        function select(idx) {
            const it = items[idx];
            if (!it) return;
            hide();
            // Dòng "➕ thêm mới": không phải một gợi ý, mà là lệnh tạo bản ghi mới
            if (it.__create) {
                opts.createItem.onCreate(it.query, applyValue);
                return;
            }
            applyValue(textOf(it));
            typed = false;
            if (!multi) fill(it.data || it);
            if (opts.onSelect) opts.onSelect(it);
        }

        function show(found, q, keepActive) {
            if (document.activeElement !== input) return;   // kết quả về sau khi đã rời ô
            items = found.slice(0, maxItems);
            const extra = createRow(q, items);
            if (extra) items = items.concat([extra]);
            if (!keepActive) active = -1;
            renderList();
        }

        // live=false: chỉ lọc danh sách trong bộ nhớ (focus/bấm vào ô, và ngay khi gõ);
        // live=true: sau đó hỏi thêm server rồi bơm kết quả vào cuối danh sách đang hiện.
        async function query(live) {
            // Chưa gõ gì (giá trị đang có là lựa chọn cũ) thì mở TOÀN BỘ danh sách như một ô
            // chọn, không lọc theo chính nhãn đang hiển thị.
            const q = (typed || multi) ? currentQuery() : "";
            const mine = ++seq;
            const goLive = live && opts.fetchItems && q.length >= minChars;
            if (!hasMemory && !goLive) { hide(); return; }
            try {
                let found = [];
                if (hasMemory) {
                    const all = await memoryItems();
                    if (mine !== seq) return;
                    const nq = stripVN(q);
                    found = nq
                        ? all.filter(it => stripVN(`${it.label} ${it.sub || ""}`).includes(nq))
                        : all;
                    show(found, q);
                }
                if (goLive) {
                    const remote = await opts.fetchItems(q) || [];
                    if (mine !== seq) return;
                    const seen = new Set(found.map(it => String(it.value)));
                    show(found.concat(remote.filter(it => !seen.has(String(it.value)))), q, hasMemory);
                }
            } catch (e) { if (mine === seq && !hasMemory) hide(); }
        }

        input.addEventListener("input", () => {
            selectedLabel = null;
            typed = true;
            if (!multi) { fill(null); if (opts.onClear) opts.onClear(); }
            clearTimeout(timeout);
            clearTimeout(liveTimeout);
            if (hasMemory) timeout = setTimeout(() => query(false), 120);
            if (opts.fetchItems) liveTimeout = setTimeout(() => query(true), 300);
        });
        input.addEventListener("focus", () => {
            if (hasMemory) { clearTimeout(timeout); query(false); }
        });
        // Ô đang focus sẵn (vd vừa chọn xong, vừa bấm Esc) thì bấm lại vẫn xổ danh sách.
        input.addEventListener("click", () => {
            if (hasMemory && box.style.display === "none") query(false);
        });
        input.addEventListener("keydown", (e) => {
            // Đang đóng: ↓ / Alt+↓ xổ danh sách như combobox chuẩn.
            if (!isOpen()) {
                if (e.key === "ArrowDown" && hasMemory) { e.preventDefault(); query(false); }
                return;
            }
            if (e.key === "ArrowDown") { e.preventDefault(); active = Math.min(active + 1, items.length - 1); renderList(); }
            else if (e.key === "ArrowUp") { e.preventDefault(); active = Math.max(active - 1, 0); renderList(); }
            else if (e.key === "Enter") { if (active >= 0) { e.preventDefault(); select(active); } }
            else if (e.key === "Escape") { hide(); }
        });
        input.addEventListener("blur", () => {
            setTimeout(() => {
                hide();
                if (multi) return;      // ô nhiều giá trị: gõ tay tự do, không "chốt" lựa chọn
                // Chỉ xét khi người dùng CÓ gõ: giá trị do code đặt sẵn (mở đơn cũ) không phải lựa
                // chọn mới, không được kích hoạt onSelect/onFreeText chỉ vì lướt qua ô.
                if (!typed) return;
                const text = input.value.trim();
                if (!text || text === selectedLabel) return;
                // Gõ đúng nhãn một mục trong bộ nhớ (không cần bấm chọn) → coi như đã chọn
                const nt = stripVN(text);
                const hit = memoryNow().find(it => stripVN(it.label) === nt || stripVN(textOf(it)) === nt);
                if (hit) { items = [hit]; select(0); return; }
                if (opts.onFreeText && text !== lastFreeText) {
                    lastFreeText = text;
                    opts.onFreeText(text);
                }
            }, 150);
        });
        // Nút mũi tên (picker) dùng: mở/đóng danh sách. Nguồn chỉ có fetchItems (phải gõ mới có gợi ý)
        // thì không có gì để xổ — chỉ đưa con trỏ vào ô.
        return {
            isOpen,
            close: hide,
            toggle() {
                if (isOpen()) { hide(); return; }
                if (document.activeElement !== input) input.focus();   // focus tự xổ danh sách (nếu có bộ nhớ)
                else if (hasMemory) query(false);
            },
        };
    }

    // Ô chọn MỘT giá trị thay <select> dài: gõ-tìm như attach nhưng giữ giá trị như <select> — chỉ đổi
    // khi chọn một mục hoặc xóa trống ô; gõ dở rồi rời ô thì trả lại nhãn đang chọn.
    // opts = option của attach (source / localItems / fetchItems...) cộng thêm:
    //   input (ô có sẵn; bỏ trống = tạo <input> mới), value, onChange(value, item), placeholder,
    //   className, title, labelOf(value) (nhãn cho giá trị không có trong localItems, vd mã đối tượng),
    //   required (xóa trống rồi rời ô thì trả lại giá trị cũ — cho ô bắt buộc chọn một mục).
    // Bên phải luôn có mũi tên (bấm: mở/đóng danh sách); ô không bắt buộc đang có giá trị thêm nút (x) nằm
    // trước mũi tên: bấm là xóa về rỗng và gọi onChange("").
    // Ô được bọc trong <span class="sc-wrap"> (chỗ đặt nút x); ô có sẵn trên trang được bọc tại chỗ.
    // Trả {el (khung bọc — để gắn vào DOM), input, value, set(value)}.
    function picker(opts) {
        const input = opts.input || document.createElement("input");
        if (!opts.input) {
            input.type = "text";
            input.className = `form-control form-control-sm ${opts.className || ""}`.trim();
        }
        input.classList.add("sc-input");
        let required = !!opts.required;
        const wrap = document.createElement("span");
        wrap.className = required ? "sc-wrap" : "sc-wrap sc-clearable";
        if (input.parentNode) input.replaceWith(wrap);
        wrap.appendChild(input);
        const clearBtn = document.createElement("button");
        clearBtn.type = "button";
        clearBtn.className = "sc-clear";
        clearBtn.tabIndex = -1;
        clearBtn.title = "Xóa chọn";
        clearBtn.setAttribute("aria-label", "Xóa chọn");
        clearBtn.innerHTML = ICON_CLEAR;
        wrap.appendChild(clearBtn);        // ẩn khi ô bắt buộc (xem refresh)
        // Mũi tên luôn có (báo hiệu đây là combobox); (x) nằm trước mũi tên khi ô có giá trị.
        const toggleBtn = document.createElement("button");
        toggleBtn.type = "button";
        toggleBtn.className = "sc-toggle";
        toggleBtn.tabIndex = -1;
        toggleBtn.title = "Mở danh sách";
        toggleBtn.setAttribute("aria-label", "Mở danh sách");
        toggleBtn.innerHTML = ICON_DOWN;
        wrap.appendChild(toggleBtn);
        // (x) chỉ hiện khi ô có gì để xóa và đang dùng được.
        const refresh = () => {
            clearBtn.hidden = !!(required || input.disabled || (!value && !input.value));
            toggleBtn.disabled = input.disabled;
        };
        input.autocomplete = "off";
        if (opts.placeholder) input.placeholder = opts.placeholder;
        if (opts.title) input.title = opts.title;
        let value = "";
        let label = "";
        const created = {};      // nhãn của giá trị vừa tạo bằng create (không có trong localItems)
        const labelOf = (v) => {
            if (!v) return "";
            if (created[v] != null) return created[v];
            const hit = (opts.localItems ? opts.localItems() : []).find((it) => String(it.value) === v);
            return hit ? hit.label : (opts.labelOf ? opts.labelOf(v) : v);
        };
        const set = (v) => { value = v == null ? "" : String(v); label = labelOf(value); input.value = label; refresh(); };
        const change = (v, it) => {
            if (v === value) return;
            value = v;
            refresh();
            if (opts.onChange) opts.onChange(v, it);
        };
        set(opts.value);
        // create / onCreate: dòng "thêm mới" điền thẳng giá trị mới vào picker (như TomSelect create).
        let createItem = opts.createItem;
        if (!createItem && (opts.create || opts.onCreate)) {
            const cfg = typeof opts.create === "object" ? opts.create : {};
            createItem = {
                label: cfg.label,
                onCreate: async (q) => {
                    const r = opts.onCreate ? await opts.onCreate(q) : q;
                    if (r == null || r === false || r === "") return;
                    const v = String(typeof r === "object" ? r.value : r);
                    const l = String(typeof r === "object" ? (r.label ?? r.value) : r);
                    created[v] = l;
                    label = l;
                    input.value = l;
                    change(v, { value: v, label: l, created: true });
                    refresh();
                },
            };
        }
        const ctl = attach(input, Object.assign({}, opts, {
            createItem,
            onSelect: (it) => { label = String(it.label); change(String(it.value), it); },
            onClear: null,
            onFreeText: null,
        }));
        // Chạy sau xử lý blur của attach (150ms) — lúc đó gõ đúng nhãn đã được tự chọn.
        input.addEventListener("blur", () => setTimeout(() => {
            if (!input.value.trim() && !required) { label = ""; change("", null); }
            else if (input.value !== label) input.value = label;
            refresh();
        }, 200));
        input.addEventListener("input", refresh);
        // mousedown không lấy focus khỏi ô: ô đang gõ thì vẫn gõ tiếp được sau khi xóa.
        clearBtn.addEventListener("mousedown", (e) => e.preventDefault());
        toggleBtn.addEventListener("mousedown", (e) => e.preventDefault());
        toggleBtn.addEventListener("click", () => ctl.toggle());
        clearBtn.addEventListener("click", () => {
            input.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));   // đóng gợi ý nếu đang mở
            label = "";
            input.value = "";
            change("", null);
            refresh();
        });
        // Đổi cấu hình sau khi tạo (select đổi option → placeholder / bắt buộc đổi theo).
        function configure(cfg) {
            if (cfg.required != null) {
                required = !!cfg.required;
                wrap.classList.toggle("sc-clearable", !required);
            }
            if (cfg.placeholder != null) input.placeholder = cfg.placeholder;
            refresh();
        }
        // required đọc lại mỗi lần blur nên các nhánh dưới dùng biến, không dùng opts.required.
        return { el: wrap, input, get value() { return value; }, set, configure };
    }

    // Biến một <select> có sẵn (render phía server) thành combobox chuẩn: hiện ô gõ-tìm, còn <select>
    // gốc ẩn đi nhưng VẪN giữ giá trị — form submit, JS đọc/gán .value, sự kiện change, chip và
    // data-autosubmit của thanh lọc chạy như cũ. Option value "" thành placeholder; select required
    // (hoặc không có option rỗng) thì ô bắt buộc chọn. Tự áp cho mọi <select data-combobox>.
    const nativeValue = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
    const nativeIndex = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "selectedIndex");
    function enhance(select, extra) {
        if (select._combobox) return select._combobox;
        extra = extra || {};
        const opts = () => Array.from(select.options);
        const wasRequired = select.required;   // select.required bị tắt bên dưới nên ghi nhớ ở đây
        // Placeholder / bắt buộc suy ra từ option rỗng — đọc lại mỗi lần option đổi (select nạp bằng JS sau).
        const emptyOpt = () => opts().find((o) => o.value === "");
        const placeholderOf = () => { const e = emptyOpt(); return e ? e.text.trim().replace(/^-+\s*|\s*-+$/g, "") : ""; };
        const requiredNow = () => wasRequired || !emptyOpt();
        const maxOptions = Number(extra.maxOptions || select.dataset.maxOptions) || undefined;
        const create = extra.create ?? (select.hasAttribute("data-create") ? true : undefined);
        const input = document.createElement("input");
        input.type = "text";
        input.className = select.className.replace(/\bform-select\b/g, "form-control").replace(/\bform-select-(sm|lg)\b/g, "form-control-$1");
        if (select.id) {
            input.id = `${select.id}__cb`;
            document.querySelectorAll(`label[for="${select.id}"]`).forEach((l) => { l.htmlFor = input.id; });
        }
        const p = picker({
            input, required: requiredNow(), title: select.title || null,
            placeholder: placeholderOf(), maxOptions, create, onCreate: extra.onCreate,
            localItems: () => opts().filter((o) => o.value !== "").map((o) => ({ value: o.value, label: o.text.trim() })),
            value: select.value,
            onChange: (v, it) => {
                if (it && it.created && !opts().some((o) => o.value === v)) select.add(new Option(it.label, v));
                nativeValue.set.call(select, v);
                select.dispatchEvent(new Event("change", { bubbles: true }));
            },
        });
        input.required = wasRequired;
        select.required = false;           // select ẩn không nhận được focus khi trình duyệt báo thiếu
        input.disabled = select.disabled;
        select.hidden = true;
        select.after(p.el);
        // JS của trang gán .value / đổi option / reset form → ô hiển thị theo.
        const sync = () => {
            input.disabled = select.disabled;
            p.configure({ required: requiredNow(), placeholder: placeholderOf() });
            p.set(nativeValue.get.call(select));
        };
        [["value", nativeValue], ["selectedIndex", nativeIndex]].forEach(([prop, native]) => {
            Object.defineProperty(select, prop, {
                configurable: true,
                get() { return native.get.call(this); },
                set(v) { native.set.call(this, v); sync(); },
            });
        });
        select.addEventListener("change", sync);
        new MutationObserver(sync).observe(select, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["disabled", "selected", "value", "label"] });
        if (select.form) select.form.addEventListener("reset", () => setTimeout(sync));
        sync();                            // select bị khóa sẵn → ẩn nút (x)
        select._combobox = p;
        select._comboboxSync = sync;
        return p;
    }
    // Đọc lại option/placeholder/required/disabled của select đã enhance (select nạp option bằng JS).
    function refresh(select) {
        if (!select._combobox) return enhance(select);
        select._comboboxSync();
        return select._combobox;
    }
    document.querySelectorAll("select[data-combobox]").forEach(enhance);

    return { attach, register, fromApi, stripVN, picker, enhance, refresh };
})();
