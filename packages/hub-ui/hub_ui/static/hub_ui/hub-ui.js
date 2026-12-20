/* ==========================================================================
   Hub UI — JS dùng chung cho giao diện quản trị (nạp bằng {% static 'hub_ui/hub-ui.js' %}).

   Module (đều gắn vào window):
     HubFmt        number / decimal / parseNumber / vnd / date / stripVN — MỘT chỗ đọc và định dạng số ở client.
     HubNumber     ô nhập số: input[data-hub-number] + get(el) / set(el, v) / commit(el).
     HubState      nhớ trạng thái nhỏ theo trang trong localStorage (an toàn khi bị chặn).
     HubApi        fetch JSON có CSRF, ném HubApi.Error({status, message}), toast lỗi chuẩn; deleteItem xóa dòng.
     HubDom        loadImage, toggleWhen (ẩn/hiện khối theo select), filterRows (lọc dòng không dấu), selectAll.
     HubFilterBar  thanh lọc thu gọn/mở rộng, chip tóm tắt, nhớ trạng thái, nút Xem có spinner.
     HubPeriod     chọn kỳ: month (◀ tháng/năm ▶), range (preset + từ/đến), day (◀ ngày ▶).
     HubTable      bảng: vừa viewport, loading overlay, empty-state, sort client theo th[data-sort].
     HubFrame      mọi <iframe> hiện "Đang tải…" đến khi load; tự chạy, tắt bằng data-hub-frame="off".
   Locale số: dự án khai bằng <html data-hub-locale="vi-VN"> ({% hub_locale_attr %}). Không khai thì
   HubNumber không đụng vào ô nhập. KHÔNG bao giờ lấy locale của trình duyệt / hệ điều hành.
   Tự khởi tạo theo data-attribute khi DOMContentLoaded:
     [data-hub-filterbar], [data-hub-period], [data-hub-table]
   Nút xóa bản ghi: <button data-hub-delete="/api/.../delete/" data-confirm="Xóa X?" data-success="Đã xóa X." data-row="row-id">
   ========================================================================== */
(function () {
    "use strict";

    // ------------------------------------------------------------------ HubFmt
    // Làm tròn: half away from zero trên số thập phân NHƯ ĐÃ VIẾT (1.005 → "1,01", 2.5 → "3", -2.5 → "-3"),
    // không qua nhị phân của float; kết quả về 0 thì không có dấu. Rỗng/null/không phải số → "".
    // Giống hệt hub_ui.formatting (Python). Số JS lớn hơn 2^53 đã mất độ chính xác trước khi vào đây —
    // muốn chính xác tuyệt đối hãy truyền chuỗi số (vd "12345678901234567890.125").
    const NUM_RE = /^([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?$/;
    const MAX_EXP = 400; // mũ vượt ngưỡng coi như không phải số (cùng ngưỡng với Python)

    /** Số/chuỗi → {neg, int, frac} (chuỗi chữ số, không mũ) hoặc null nếu rỗng/không phải số. */
    function decParts(v) {
        let s;
        if (v === null || v === undefined) return null;
        if (typeof v === "boolean") s = v ? "1" : "0";
        else if (typeof v === "number") { if (!Number.isFinite(v)) return null; s = String(v); }
        else if (typeof v === "string") s = v.trim();
        else return null;
        const m = NUM_RE.exec(s);
        if (!m || (m[2] === "" && !m[3])) return null;
        let int = m[2], frac = m[3] || "";
        const exp = m[4] ? parseInt(m[4], 10) : 0;
        if (Math.abs(exp) > MAX_EXP) return null;
        if (exp > 0) {
            frac = frac.padEnd(exp, "0");
            int += frac.slice(0, exp);
            frac = frac.slice(exp);
        } else if (exp < 0) {
            int = int.padStart(-exp, "0");
            frac = int.slice(int.length + exp) + frac;
            int = int.slice(0, int.length + exp);
        }
        return { neg: m[1] === "-", int, frac };
    }

    /** Làm tròn half away from zero về dec số lẻ; trả { neg, int, frac } với frac dài đúng dec. */
    function roundParts(p, dec) {
        let int = p.int, frac = p.frac;
        if (frac.length <= dec) {
            frac = frac.padEnd(dec, "0");
        } else {
            const up = frac.charCodeAt(dec) >= 53; // chữ số kế tiếp >= 5
            const digits = (int + frac.slice(0, dec)).split("");
            if (up) {
                let i = digits.length - 1;
                while (i >= 0 && digits[i] === "9") { digits[i] = "0"; i--; }
                if (i < 0) digits.unshift("1"); else digits[i] = String(Number(digits[i]) + 1);
            }
            const all = digits.join("");
            int = all.slice(0, all.length - dec);
            frac = all.slice(all.length - dec);
        }
        int = int.replace(/^0+(?=\d)/, "");
        if (int === "") int = "0";
        const zero = /^0*$/.test(int + frac);
        return { neg: p.neg && !zero, int, frac };
    }

    // ------------------------------------------------------------- Locale số
    // Thêm locale = thêm một dòng ở đây và ở NUMBER_LOCALES của hub_ui/formatting.py (test so hai bảng).
    const NUMBER_LOCALES = {
        "vi-VN": { group: ".", decimal: "," },
        "en-US": { group: ",", decimal: "." },
    };
    const warned = {};

    /** Tên locale dự án khai (hoặc tên truyền vào); null = không khai / không biết. */
    function localeName(locale) {
        const root = document.documentElement;
        const name = locale || (root && root.getAttribute ? root.getAttribute("data-hub-locale") : null);
        if (!name) return null;
        if (Object.prototype.hasOwnProperty.call(NUMBER_LOCALES, name)) return name;
        if (!warned[name]) {
            warned[name] = true;
            console.warn(`hub-ui: locale số "${name}" không có, coi như không khai.`);
        }
        return null;
    }

    // Trim cùng tập ký tự với Python (trim() của JS và strip() của Python khác nhau).
    const TRIM_RE = /^[ \t\r\n\f\v\u00a0\u202f]+|[ \t\r\n\f\v\u00a0\u202f]+$/g;
    const MACHINE_RE = /^-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)$/;

    /** Chữ người dùng viết → { text: số kiểu máy "-1234.5", places: số chữ số lẻ đã viết };
     *  rỗng → { text: "" }; sai dạng → null. rules = null: chỉ nhận số kiểu máy. */
    function readNumber(input, rules) {
        const body = String(input ?? "").replace(TRIM_RE, "");
        if (body === "") return { text: "", places: 0 };
        const sign = body.startsWith("-") ? "-" : "";
        const digits = body.slice(sign.length);
        let int, frac = "";
        if (!rules) {
            if (!MACHINE_RE.test(body)) return null;
            [int, frac = ""] = digits.split(".");
        } else {
            const g = "\\" + rules.group, d = "\\" + rules.decimal;
            let m = new RegExp(`^([0-9]+|[0-9]{1,3}(?:${g}[0-9]{3})+)${d}([0-9]+)$`).exec(digits);
            if (m) {
                int = m[1].split(rules.group).join("");
                frac = m[2];
            } else if (new RegExp(`^[1-9][0-9]{0,2}(?:${g}[0-9]{3})+$`).test(digits)) {
                int = digits.split(rules.group).join("");
            } else {
                m = new RegExp(`^([0-9]+)(?:${g}([0-9]+))?$`).exec(digits);
                if (!m) return null;
                int = m[1];
                frac = m[2] || "";
            }
        }
        return { text: sign + (int || "0") + (frac ? "." + frac : ""), places: frac.length };
    }

    /** Ghép {neg,int} + phần lẻ theo locale; không khai locale thì kiểu VN như các bản trước. */
    function joinNumber(p, frac, locale) {
        const r = NUMBER_LOCALES[localeName(locale) || "vi-VN"];
        return (p.neg ? "-" : "") + p.int.replace(/\B(?=(?:\d{3})+(?!\d))/g, r.group) + (frac ? r.decimal + frac : "");
    }

    /** Chữ HIỂN THỊ trong bảng (cho phép đơn vị: "3.000 ₫") → số hoặc null, khi dự án đã khai locale.
     *  Cùng quy tắc với parseNum của hub-grid.js (file đó chạy độc lập nên có bản riêng: sửa quy tắc thì sửa cả hai). */
    function readDisplayed(s, rules) {
        let t = String(s ?? "").replace(/[^\d.,\-]/g, "");
        if (rules.decimal === ".") t = t.replace(/[.,]/g, (c) => (c === "." ? "," : "."));
        if (!t) return null;
        if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
        else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(t) || (t.match(/\./g) || []).length > 1) t = t.replace(/\./g, "");
        if (!/^-?(\d+\.?\d*|\.\d+)$/.test(t)) return null;
        const n = Number(t);
        return Number.isFinite(n) ? n : null;
    }

    const HubFmt = {
        /** Locale dự án khai trên <html data-hub-locale>, hoặc null. */
        locale() { return localeName(); },
        /** Bảng khai báo các locale: { "vi-VN": {group, decimal}, ... }. */
        locales: NUMBER_LOCALES,
        /** 1234567.891 → "1.234.567,89" (dec số lẻ, mặc định 0; luôn đủ dec số lẻ). Rỗng/không phải số → "".
         *  v là số kiểu máy; dấu theo locale (tham số, rồi locale dự án, không có thì vi-VN). */
        number(v, dec = 0, locale) {
            const p = decParts(v);
            if (!p) return "";
            const r = roundParts(p, dec);
            return joinNumber(r, r.frac, locale);
        },
        /** Tiền VND: làm tròn 0 lẻ, không ký hiệu. */
        vnd(v, locale) { return HubFmt.number(v, 0, locale); },
        /** Số có phân cách, GIỮ phần lẻ thực có (tối đa maxDec, không ép thêm số 0): 1234.5 → "1.234,5",
         *  1234 → "1.234". Cho số lượng / đơn giá và giá trị hiện trong ô HubNumber. Rỗng/không phải số → "". */
        decimal(v, maxDec = 2, locale) {
            const p = decParts(v);
            if (!p) return "";
            const r = roundParts(p, maxDec);
            return joinNumber(r, r.frac.replace(/0+$/, ""), locale);
        },
        /** Chữ người dùng viết → số; rỗng / sai dạng → null. Có locale (tham số hoặc dự án khai): quy tắc
         *  chặt, giống hub_ui.formatting.parse_number. Không khai: như 1.3.1 (kiểu VN, bỏ ký tự lạ). */
        parseNumber(text, locale) {
            const name = localeName(locale);
            if (!name) {
                const s = String(text ?? "").replace(/[^\d,-]/g, "").replace(",", ".");
                const n = s === "" ? NaN : Number(s);
                return Number.isNaN(n) ? null : n;
            }
            const read = readNumber(text, NUMBER_LOCALES[name]);
            if (!read || read.text === "") return null;
            const n = Number(read.text);
            return Number.isFinite(n) ? n || 0 : null;
        },
        /** "2026-09-03" | Date → "03/09/2026". Chuỗi không parse được trả nguyên. */
        date(v) {
            if (!v) return "";
            const d = v instanceof Date ? v : new Date(String(v).length === 10 ? v + "T00:00:00" : v);
            if (Number.isNaN(d.getTime())) return String(v);
            const p = (x) => String(x).padStart(2, "0");
            return `${p(d.getDate())}/${p(d.getMonth() + 1)}/${d.getFullYear()}`;
        },
        /** "2026-09-03" → "03/09/26" (ô ngày gọn). */
        date2(v) {
            const d = HubFmt.date(v);
            return d.length === 10 ? d.slice(0, 6) + d.slice(8) : d;
        },
        /** Date → "yyyy-mm-dd" (giá trị cho input[type=date]). */
        isoDate(d) {
            const p = (x) => String(x).padStart(2, "0");
            return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
        },
        /** Bỏ dấu tiếng Việt + lowercase để so khớp không dấu. */
        stripVN(s) {
            return String(s ?? "").toLowerCase().normalize("NFD")
                .replace(/[̀-ͯ]/g, "").replace(/đ/g, "d");
        },
        /** Escape cho HTML text lẫn giá trị thuộc tính (& < > " '). */
        escapeHtml(s) {
            return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
                .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
        },
    };

    // ---------------------------------------------------------------- HubState
    const HubState = {
        get(key, fallback = null) {
            try {
                const raw = window.localStorage.getItem("hub." + key);
                return raw === null ? fallback : JSON.parse(raw);
            } catch (e) { return fallback; }
        },
        set(key, value) {
            try { window.localStorage.setItem("hub." + key, JSON.stringify(value)); } catch (e) { /* bị chặn */ }
        },
        remove(key) {
            try { window.localStorage.removeItem("hub." + key); } catch (e) { /* bị chặn */ }
        },
    };

    // ------------------------------------------------------------------ HubTabs
    // Tab chọn theo #hash trên URL (gửi link là mở đúng tab), không có #hash thì lấy tab nhớ trong trình duyệt.
    //   const tabs = HubTabs.hash(["a", "b"], { store: "trang.tab", onChange: (k) => render() });
    //   tabs.current → tab đang chọn; tabs.select("b") → đổi tab (ghi #b lên URL + nhớ + gọi onChange).
    const HubTabs = {
        hash(keys, { store = null, fallback = keys[0], onChange = null } = {}) {
            const ok = (k) => keys.includes(k);
            const fromHash = () => { try { return decodeURIComponent(location.hash.slice(1)); } catch (e) { return ""; } };
            const write = (k) => {
                if (fromHash() !== k) history.replaceState(history.state, "", `${location.pathname}${location.search}#${encodeURIComponent(k)}`);
            };
            let cur = ok(fromHash()) ? fromHash() : (store ? HubState.get(store, fallback) : fallback);
            if (!ok(cur)) cur = fallback;
            write(cur);
            const ctl = {
                get current() { return cur; },
                select(k) {
                    if (!ok(k)) return;
                    cur = k;
                    if (store) HubState.set(store, k);
                    write(k);
                    if (onChange) onChange(k);
                },
            };
            window.addEventListener("hashchange", () => { const k = fromHash(); if (ok(k) && k !== cur) ctl.select(k); });
            return ctl;
        },
    };

    // ------------------------------------------------------------------ HubApi
    class HubApiError extends Error {
        constructor(message, status, data) { super(message); this.status = status; this.data = data; }
    }
    const HubApi = {
        Error: HubApiError,
        csrf() {
            // CSRF_USE_SESSIONS=True: token nằm trong session, KHÔNG có cookie csrftoken hợp lệ.
            // Ưu tiên token do server render vào trang; cookie chỉ là fallback cuối (có thể là
            // cookie cũ/của app khác cùng hostname -> "CSRF token incorrect").
            const meta = document.querySelector('meta[name="csrf-token"]');
            if (meta && meta.content) return meta.content;
            const el = document.querySelector("[name=csrfmiddlewaretoken]");
            if (el && el.value) return el.value;
            const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
            return m ? decodeURIComponent(m[1]) : "";
        },
        /** GET url?params → JSON. params: object (bỏ giá trị null/undefined/""). */
        async get(url, params) {
            return HubApi.request(HubApi.withQuery(url, params), { method: "GET" });
        },
        /** POST JSON body → JSON. */
        async post(url, body, opts = {}) {
            return HubApi.request(url, {
                method: opts.method || "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body ?? {}),
            });
        },
        /** POST FormData (upload) → JSON. */
        async postForm(url, formData) {
            return HubApi.request(url, { method: "POST", body: formData });
        },
        withQuery(url, params) {
            if (!params) return url;
            const q = new URLSearchParams();
            Object.entries(params).forEach(([k, v]) => {
                if (v === null || v === undefined || v === "") return;
                if (Array.isArray(v)) v.forEach((x) => q.append(k, x)); else q.append(k, v);
            });
            const s = q.toString();
            return s ? url + (url.includes("?") ? "&" : "?") + s : url;
        },
        /** Như request nhưng KHÔNG ném khi HTTP lỗi: trả {ok, status, data} để trang tự xử lý từng mã.
         *  Chỉ ném HubApiError (status 0) khi mất kết nối. */
        async send(url, init = {}) {
            const headers = Object.assign({ "X-Requested-With": "XMLHttpRequest" }, init.headers || {});
            if ((init.method || "GET").toUpperCase() !== "GET") headers["X-CSRFToken"] = HubApi.csrf();
            let res;
            try {
                res = await fetch(url, Object.assign({ credentials: "same-origin" }, init, { headers }));
            } catch (e) {
                throw new HubApiError("Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.", 0, null);
            }
            const ct = res.headers.get("content-type") || "";
            const data = ct.includes("json") ? await res.json().catch(() => ({})) : await res.text().catch(() => "");
            return { ok: res.ok, status: res.status, data };
        },
        /** Gọi API, trả data đã parse; HTTP lỗi → ném HubApiError(message, status, data). */
        async request(url, init = {}) {
            const { ok, status, data } = await HubApi.send(url, init);
            if (!ok) {
                const msg = (data && typeof data === "object" && (data.error || data.detail || data.message))
                    || (status === 403 ? "Bạn không có quyền thực hiện thao tác này."
                        : status === 404 ? "Không tìm thấy dữ liệu yêu cầu."
                            : `Máy chủ trả lỗi ${status}.`);
                throw new HubApiError(String(msg), status, data);
            }
            return data;
        },
        /** Xóa một bản ghi bằng DELETE: hỏi xác nhận → gọi API → gỡ dòng #rowId → toast. Trả true nếu đã xóa.
         *  opts: {confirm, success, rowId, okText = "Xóa", button}. Trong lúc chờ máy chủ, nút Xóa của dialog
         *  và `button` (nút đã bấm, nếu có) hiện trạng thái chờ (HubBusy). Lỗi hiện qua showError. */
        async deleteItem(url, opts) {
            const ask = { variant: "danger", okText: opts.okText || "Xóa" };
            const call = () => (opts.button
                ? HubBusy.during(opts.button, () => HubApi.request(url, { method: "DELETE" }))
                : HubApi.request(url, { method: "DELETE" }));
            try {
                if (UIDialog.actions) {   // dialog chờ máy chủ xong mới đóng
                    if (!await UIDialog.confirm(opts.confirm, Object.assign(ask, { action: call }))) return false;
                } else {                  // ui_dialog.html cũ (app tự chép): hỏi rồi mới gọi
                    if (!await UIDialog.confirm(opts.confirm, ask)) return false;
                    await call();
                }
                const row = opts.rowId ? document.getElementById(opts.rowId) : null;
                if (row) row.remove();
                UIDialog.toast(opts.success, "success");
                return true;
            } catch (err) {
                HubApi.showError(err);
                return false;
            }
        },
        /** Hiện lỗi chuẩn: toast cho lỗi ngắn, dialog cho lỗi dài. Trả về message. */
        showError(err, prefix = "") {
            const msg = (prefix ? prefix + " " : "") + (err && err.message ? err.message : String(err));
            if (window.UIDialog) {
                if (msg.length > 120) UIDialog.alert(msg, { variant: "danger" }); else UIDialog.toast(msg, "danger");
            } else {
                console.error(msg);
            }
            return msg;
        },
    };

    // ----------------------------------------------------------------- HubBusy
    // Trạng thái "đang chờ" của một nút hoặc một vùng (popup, khung nội dung): người dùng thấy việc đang
    // chạy thay vì nút im lặng, và không bấm lặp được. Dấu hiệu: thuộc tính data-hub-busy (kiểu: button,
    // inner = nút đã có .spinner-border riêng, region = vùng), class is-loading, aria-busy; nút kiểu button
    // thêm class hub-busy-btn để hub-ui.css vẽ spinner (không cần Bootstrap hay Tabler).
    const HubBusy = (function () {
        const BUTTON = "button, input[type=submit], input[type=button], input[type=reset], a, [role=button]";
        const pending = new WeakMap();   // phần tử → Promise của during() đang chạy
        const fromSubmit = new Set();    // nút bật do submit form (tắt khi trang quay lại từ bfcache)

        function resolve(el) {
            if (typeof el === "string") return document.getElementById(el) || document.querySelector(el);
            return el || null;
        }

        /** Bật/tắt trạng thái chờ. Nút: disabled (hoặc aria-disabled với <a>), spinner trước chữ; tắt thì
         *  trả disabled như trước khi bật. Vùng: lớp phủ "Đang tải..." của .hub-loading. Trả phần tử. */
        function set(target, on = true) {
            const el = resolve(target);
            if (!el) return null;
            on = !!on;
            if (on === el.hasAttribute("data-hub-busy")) return el;
            if (on) {
                const button = el.matches(BUTTON);
                const kind = !button ? "region" : (el.querySelector(".spinner-border") ? "inner" : "button");
                el.setAttribute("data-hub-busy", kind);
                el.setAttribute("aria-busy", "true");
                el.classList.add("is-loading");
                if (kind === "button") el.classList.add("hub-busy-btn");
                if (!button) {
                    el.__hubBusyClass = !el.classList.contains("hub-loading") && !el.classList.contains("hub-table-wrap");
                    if (el.__hubBusyClass) el.classList.add("hub-loading");
                } else if ("disabled" in el) {
                    el.__hubBusyWas = el.disabled;
                    el.disabled = true;
                } else {
                    el.__hubBusyWas = el.getAttribute("aria-disabled");
                    el.setAttribute("aria-disabled", "true");
                }
                return el;
            }
            const kind = el.getAttribute("data-hub-busy");
            el.removeAttribute("data-hub-busy");
            el.removeAttribute("aria-busy");
            el.classList.remove("is-loading", "hub-busy-btn");
            fromSubmit.delete(el);
            if (kind === "region") {
                if (el.__hubBusyClass) el.classList.remove("hub-loading");
            } else if ("disabled" in el) {
                el.disabled = !!el.__hubBusyWas;
            } else if (el.__hubBusyWas === null || el.__hubBusyWas === undefined) {
                el.removeAttribute("aria-disabled");
            } else {
                el.setAttribute("aria-disabled", el.__hubBusyWas);
            }
            return el;
        }

        function isBusy(target) {
            const el = resolve(target);
            return !!el && el.hasAttribute("data-hub-busy");
        }

        /** Chờ trong khi `work` chạy: work là Promise hoặc hàm trả Promise. Tắt khi xong, kể cả khi lỗi
         *  (lỗi vẫn ném ra cho nơi gọi). Phần tử đang chờ thì KHÔNG chạy work lần nữa: trả Promise đang
         *  chạy (hoặc Promise rỗng nếu trạng thái do set() bật). */
        function during(target, work) {
            const el = resolve(target);
            if (el && el.hasAttribute("data-hub-busy")) return pending.get(el) || Promise.resolve(undefined);
            if (el) set(el, true);
            let job;
            try {
                job = Promise.resolve(typeof work === "function" ? work() : work);
            } catch (e) {
                job = Promise.reject(e);
            }
            if (!el) return job;
            const done = job.finally(() => { pending.delete(el); set(el, false); });
            pending.set(el, done);
            return done;
        }

        // Nút đang chờ không nhận bấm, kể cả <a> và [role=button] (không có disabled). Vùng đang chờ đã có
        // lớp phủ chặn chuột.
        function guard(ev) {
            const el = ev.target && ev.target.closest
                && ev.target.closest('[data-hub-busy="button"], [data-hub-busy="inner"]');
            if (!el) return;
            ev.preventDefault();
            ev.stopImmediatePropagation();
        }

        /** Form hoặc nút submit có data-hub-busy-submit: nút vừa bấm hiện chờ. Bật sau một tick, khi trình
         *  duyệt đã lấy name=value của nút; không bật nếu có handler đã preventDefault. Giá trị thuộc tính là
         *  số mili giây tự tắt (cho submit tải file, mở tab mới: trang không đổi nên không ai tắt). */
        function onSubmit(ev) {
            const form = ev.target;
            if (!form || form.nodeName !== "FORM") return;
            let button = ev.submitter || null;
            if (button && button.form !== form) button = null;
            const owner = button && button.hasAttribute("data-hub-busy-submit") ? button
                : form.hasAttribute("data-hub-busy-submit") ? form : null;
            if (!owner) return;
            if (!button) button = form.querySelector("button[type=submit], button:not([type]), input[type=submit]");
            if (!button) return;
            const ms = Number(owner.getAttribute("data-hub-busy-submit"));
            setTimeout(() => {
                if (ev.defaultPrevented || button.hasAttribute("data-hub-busy")) return;
                set(button, true);
                fromSubmit.add(button);
                if (ms > 0) setTimeout(() => { if (fromSubmit.has(button)) set(button, false); }, ms);
            }, 0);
        }

        /** Ô không hợp lệ (validate HTML5) chặn submit: nút của form đó không được ở trạng thái chờ. */
        function onInvalid(ev) {
            const form = ev.target && ev.target.form;
            if (form) Array.from(fromSubmit).filter((b) => b.form === form).forEach((b) => set(b, false));
        }

        if (typeof document !== "undefined" && document.addEventListener) {
            document.addEventListener("click", guard, true);
            document.addEventListener("submit", onSubmit);
            document.addEventListener("invalid", onInvalid, true);
            // Back/Forward khôi phục trang (bfcache) với nút còn quay: trả về bình thường.
            window.addEventListener("pageshow", (ev) => {
                if (ev.persisted) Array.from(fromSubmit).forEach((b) => set(b, false));
            });
        }
        return { set, during, isBusy };
    })();

    // ------------------------------------------------------------------ HubDom
    const HubDom = {
        /** Nạp ảnh (URL / data URL) → Promise<HTMLImageElement>; lỗi → reject. */
        loadImage(src) {
            return new Promise((resolve, reject) => {
                const img = new Image();
                img.onload = () => resolve(img);
                img.onerror = reject;
                img.src = src;
            });
        },
        /** Hiện khối #blockId khi giá trị của #selectId === value, ngược lại ẩn (display none). */
        toggleWhen(selectId, blockId, value) {
            document.getElementById(blockId).style.display =
                document.getElementById(selectId).value === value ? "" : "none";
        },
        /** Lọc các dòng theo ô tìm không dấu: dòng không chứa chuỗi trong #inputId thì hidden. */
        filterRows(inputId, rowsSelector) {
            const q = HubFmt.stripVN(document.getElementById(inputId).value || "");
            document.querySelectorAll(rowsSelector).forEach((tr) => {
                tr.hidden = !HubFmt.stripVN(tr.textContent).includes(q);
            });
        },
        /** Ô "chọn tất cả": đặt mọi checkbox rowSelector (không disabled) theo master rồi cập nhật thanh hàng loạt. */
        selectAll(master, rowSelector) {
            document.querySelectorAll(rowSelector + ":not(:disabled)").forEach((cb) => { cb.checked = master.checked; });
            HubDom.syncBulkBar(rowSelector);
        },
        /** Cập nhật thanh thao tác hàng loạt: #bulk-sign-btn hiện khi có dòng tick, #selected-count là số dòng. */
        syncBulkBar(rowSelector) {
            const n = document.querySelectorAll(rowSelector + ":checked").length;
            document.getElementById("bulk-sign-btn").hidden = n === 0;
            document.getElementById("selected-count").innerText = n;
        },
    };

    // ------------------------------------------------------------ HubFilterBar
    // Mọi ô lọc (.hub-field) nằm chung một vùng flex-wrap. Chỉ khi tràn quá MỘT dòng mới có nút thu gọn;
    // thu gọn = giữ nguyên dòng đầu (kỳ, ô tìm...), ẩn các dòng sau và tóm tắt chúng bằng chip.
    const HubFilterBar = {
        init(root) {
            if (!root || root.__hubInit) return;
            root.__hubInit = true;
            const key = root.dataset.key || location.pathname;
            const toggle = root.querySelector("[data-hub-filter-toggle]");

            // Mặc định: có kết quả → thu gọn; chưa có → mở. Trạng thái người dùng chọn tay được nhớ theo trang,
            // nhưng chỉ áp khi trang có kết quả (không kết quả thì luôn mở để nhập).
            const def = root.dataset.default === "collapsed";
            const remembered = HubState.get("filter." + key, null);
            let collapsed = def;
            if (def && remembered !== null) collapsed = remembered === "collapsed";
            root.classList.toggle("is-collapsed", collapsed);

            if (toggle) toggle.addEventListener("click", () => {
                const now = !root.classList.contains("is-collapsed");
                HubState.set("filter." + key, now ? "collapsed" : "expanded");
                HubFilterBar.collapse(root, now);
                if (!now) HubFilterBar.focusFirst(root);
            });
            const form = root.querySelector("form");
            if (form) {
                form.addEventListener("submit", () => HubFilterBar.busy(root, true));
                // Back/Forward (bfcache) khôi phục trang đang ở trạng thái loading: trả nút Xem về bình thường
                window.addEventListener("pageshow", (ev) => { if (ev.persisted) HubFilterBar.busy(root, false); });
                // Enter trong ô lọc = Xem; Esc = xóa ô đang gõ
                form.addEventListener("keydown", (ev) => {
                    if (ev.key === "Escape" && ev.target.matches("input[type=text], input[type=search]")) {
                        ev.target.value = ""; ev.target.dispatchEvent(new Event("input", { bubbles: true }));
                    }
                });
                form.addEventListener("change", () => HubFilterBar.updateChips(root));
                // Trang bật data-autosubmit: đổi select/ngày là Xem luôn
                if (root.dataset.autosubmit !== undefined) {
                    form.addEventListener("change", (ev) => {
                        if (ev.target.matches("select, input[type=date], .hub-period input[type=hidden]") && form.requestSubmit) form.requestSubmit();
                    });
                }
            }
            HubFilterBar.layout(root);
            // Đo lại khi bề rộng thanh lọc đổi mà không có sự kiện resize (vd thanh cuộn dọc biến mất sau
            // khi HubTable co bảng vừa viewport) — nếu không, đo lúc còn thanh cuộn sẽ tưởng tràn dòng.
            if (window.ResizeObserver) {
                // Bề rộng lúc đo lần đầu (ngay đây): lần gọi đầu của observer đến ở frame sau, có thể đã
                // sau khi thanh cuộn biến mất, nên so với giá trị này chứ không bỏ qua lần gọi đầu.
                let width = Math.round(root.clientWidth);
                new ResizeObserver(() => {
                    const w = Math.round(root.clientWidth);
                    if (w !== width) { width = w; HubFilterBar.layout(root); }
                }).observe(root);
            }
        },
        fields(root) {
            return Array.from(root.querySelectorAll(".hub-filterbar-fields .hub-field"));
        },
        /** Đo xem các ô có tràn quá 1 dòng không; gắn is-folded cho ô ở dòng 2+ khi đang thu gọn. */
        layout(root) {
            root = HubFilterBar.resolve(root);
            if (!root) return;
            const fields = HubFilterBar.fields(root);
            const toggle = root.querySelector("[data-hub-filter-toggle]");
            // Đo ở trạng thái MỞ (không chip, có nút thu gọn) để kết quả không phụ thuộc trạng thái hiện tại.
            const wasCollapsed = root.classList.contains("is-collapsed");
            root.classList.remove("is-collapsed");
            fields.forEach((f) => f.classList.remove("is-folded"));
            // Đo khi nút thu gọn đang ẨN: nút chiếm chỗ trên dòng, nếu bật lên rồi mới đo thì chính nó
            // đẩy ô cuối xuống dòng 2 (tưởng tràn). Không tràn khi ẩn nút thì giữ ẩn.
            if (toggle) toggle.hidden = true;
            const visible = fields.filter((f) => !f.hidden && f.offsetParent !== null);
            const firstTop = visible.length ? Math.min(...visible.map((f) => f.offsetTop)) : 0;
            const below = () => visible.filter((f) => f.offsetTop > firstTop + 4);
            let folded = below();
            root.__multiRow = folded.length > 0;
            if (toggle) toggle.hidden = !root.__multiRow;
            if (root.__multiRow && toggle) folded = below();   // nút vừa hiện có thể đẩy thêm ô xuống dòng 2
            if (wasCollapsed && root.__multiRow) {
                root.classList.add("is-collapsed");
                folded.forEach((f) => f.classList.add("is-folded"));
            }
            HubFilterBar.updateChips(root);
        },
        /** Bật/tắt trạng thái đang gửi của nút Xem (trang tải bằng JS gọi busy(root,false) khi xong). */
        busy(root, on = true) {
            root = HubFilterBar.resolve(root);
            if (!root) return;
            root.querySelectorAll(".btn[data-loading]").forEach((b) => HubBusy.set(b, on));
        },
        /** Thu gọn / mở rộng bằng code (chỉ có tác dụng khi ô lọc tràn quá 1 dòng). */
        collapse(root, on = true) {
            root = HubFilterBar.resolve(root);
            if (!root) return;
            root.classList.toggle("is-collapsed", !!on);
            HubFilterBar.layout(root);
            HubTable.fitAll();
        },
        /** Trang tải bằng JS gọi sau khi có kết quả: thu gọn theo mặc định trừ khi người dùng đã chọn mở. */
        onResults(root) {
            root = HubFilterBar.resolve(root);
            if (!root) return;
            const remembered = HubState.get("filter." + (root.dataset.key || location.pathname), null);
            HubFilterBar.collapse(root, remembered !== "expanded");
        },
        resolve(root) {
            if (typeof root === "string") return document.querySelector(root);
            return root || document.querySelector("[data-hub-filterbar]");
        },
        focusFirst(root) {
            const f = HubFilterBar.fields(root).find((x) => x.offsetTop > 0) || HubFilterBar.fields(root)[0];
            const el = f && f.querySelector("input:not([type=hidden]), select, button");
            if (el) el.focus();
        },
        /** Chip tóm tắt giá trị của các ô đang bị ẩn (dòng 2+) khi thu gọn. */
        updateChips(root) {
            const box = root.querySelector("[data-hub-chips]");
            const toggle = root.querySelector("[data-hub-filter-toggle]");
            if (!box) return;
            const chips = [];
            HubFilterBar.fields(root).filter((f) => f.classList.contains("is-folded")).forEach((field) => {
                const info = HubFilterBar.describe(field);
                if (info) chips.push({ field, ...info });
            });
            box.innerHTML = chips.map((c, i) =>
                `<button type="button" class="hub-chip" data-chip="${i}" title="Sửa ${HubFmt.escapeHtml(c.label)}">`
                + `${HubFmt.escapeHtml(c.label)}: <b>${HubFmt.escapeHtml(c.value)}</b></button>`).join("");
            box.querySelectorAll("[data-chip]").forEach((btn) => btn.addEventListener("click", () => {
                const f = chips[Number(btn.dataset.chip)].field;
                HubState.set("filter." + (root.dataset.key || location.pathname), "expanded");
                HubFilterBar.collapse(root, false);
                const el = f.querySelector("input:not([type=hidden]), select, button");
                if (el) el.focus();
            }));
            if (toggle) {
                const badge = toggle.querySelector(".badge");
                const n = root.classList.contains("is-collapsed") ? chips.length : 0;
                if (badge) { badge.textContent = n; badge.classList.toggle("d-none", !n); }
            }
        },
        /** {label, value} của một .hub-field hoặc null nếu trống. data-chip-value / data-chip-label ghi đè. */
        describe(field) {
            const labelEl = field.querySelector("label, .form-label");
            const label = field.dataset.chipLabel || (labelEl ? labelEl.textContent.trim().replace(/[:：]$/, "") : "");
            if (field.dataset.chipValue !== undefined) {
                return field.dataset.chipValue ? { label, value: field.dataset.chipValue } : null;
            }
            if (field.dataset.hubPeriod) {
                const v = HubPeriod.describe(field);
                return v ? { label, value: v } : null;
            }
            const tree = field.querySelector(".group-tree-btn");
            if (tree) {
                const t = tree.textContent.trim();
                return /^chọn/i.test(t) ? null : { label, value: t };
            }
            const checks = field.querySelectorAll("input[type=checkbox]:checked, input[type=radio]:checked");
            if (checks.length && !field.querySelector("select, input[type=text], input[type=date]")) {
                const names = Array.from(checks).map((c) => {
                    const l = field.querySelector(`label[for="${c.id}"]`);
                    return l ? l.textContent.trim() : c.value;
                });
                return { label, value: names.join(", ") };
            }
            const sel = field.querySelector("select");
            if (sel) {
                if (sel.multiple) {
                    const v = Array.from(sel.selectedOptions).map((o) => o.text.trim()).filter(Boolean);
                    return v.length ? { label, value: v.join(", ") } : null;
                }
                const opt = sel.selectedOptions[0];
                if (!opt || opt.value === "" || (opt.index === 0 && /^(--|tất cả|all)/i.test(opt.text.trim()))) return null;
                return { label, value: opt.text.trim() };
            }
            const inp = field.querySelector("input:not([type=hidden])");
            if (inp && inp.value) {
                return { label, value: inp.type === "date" ? HubFmt.date(inp.value) : inp.value };
            }
            return null;
        },
    };

    // ----------------------------------------------------------------- HubDate
    // Ô ngày gọn: <input type=hidden id=X value=ISO> + <input.hub-date data-hub-date-for=X> (dd/mm/yy)
    // + <button data-hub-date-pick=X> mở picker gốc. Hidden giữ ISO cho server/JS, tự bắn 'change' khi đổi.
    const HubDate = {
        parse(text) {
            const t = String(text || "").trim();
            if (!t) return "";
            let d, m, y;
            const sep = t.match(/^(\d{1,2})[\/.\-](\d{1,2})(?:[\/.\-](\d{2}|\d{4}))?$/);
            const digits = t.match(/^(\d{2})(\d{2})(\d{2}|\d{4})$/);
            if (sep) { d = +sep[1]; m = +sep[2]; y = sep[3]; }
            else if (digits) { d = +digits[1]; m = +digits[2]; y = digits[3]; }
            else return null;
            const now = new Date();
            y = y === undefined ? now.getFullYear() : (y.length === 2 ? 2000 + Number(y) : Number(y));
            const dt = new Date(y, m - 1, d);
            if (dt.getFullYear() !== y || dt.getMonth() !== m - 1 || dt.getDate() !== d) return null;
            return HubFmt.isoDate(dt);
        },
        /** Đặt ISO vào hidden, cập nhật ô text đi kèm, bắn change (silent=true để không bắn). */
        set(hidden, iso, silent = false) {
            if (!hidden) return;
            hidden.value = iso || "";
            const text = document.querySelector(`[data-hub-date-for="${hidden.id}"]`);
            if (text) { text.value = HubFmt.date2(hidden.value); text.classList.remove("is-invalid"); }
            if (!silent) hidden.dispatchEvent(new Event("change", { bubbles: true }));
        },
        initText(text) {
            if (text.__hubInit) return;
            text.__hubInit = true;
            const hidden = document.getElementById(text.dataset.hubDateFor);
            if (!hidden) return;
            text.value = HubFmt.date2(hidden.value);
            const commit = () => {
                const iso = HubDate.parse(text.value);
                if (iso === null) { text.classList.add("is-invalid"); return; }
                text.classList.remove("is-invalid");
                if (iso !== hidden.value) HubDate.set(hidden, iso);
                else text.value = HubFmt.date2(hidden.value);
            };
            text.addEventListener("change", commit);
            text.addEventListener("keydown", (ev) => { if (ev.key === "Enter") commit(); });
        },
        initPick(btn) {
            if (btn.__hubInit) return;
            btn.__hubInit = true;
            btn.addEventListener("click", () => {
                const hidden = document.getElementById(btn.dataset.hubDatePick);
                if (!hidden) return;
                let native = HubDate._native;
                if (!native) {
                    native = document.createElement("input");
                    native.type = "date"; native.className = "hub-date-native"; native.tabIndex = -1;
                    document.body.appendChild(native);
                    HubDate._native = native;
                }
                const r = btn.getBoundingClientRect();
                native.style.left = (r.left + window.scrollX) + "px";
                native.style.top = (r.bottom + window.scrollY) + "px";
                native.value = hidden.value || "";
                native.onchange = () => { if (native.value) HubDate.set(hidden, native.value); };
                try { native.showPicker(); } catch (e) { native.focus(); native.click(); }
            });
        },
        boot() {
            document.querySelectorAll("[data-hub-date-for]").forEach((el) => HubDate.initText(el));
            document.querySelectorAll("[data-hub-date-pick]").forEach((el) => HubDate.initPick(el));
        },
    };

    // --------------------------------------------------------------- HubNumber
    // <input type="text" inputmode="decimal" data-hub-number>  (data-hub-number="0" = số nguyên,
    // "3" = tối đa 3 số lẻ; mặc định 2). CHỈ hoạt động khi dự án khai locale; không khai thì ô là ô chữ
    // thường (gõ gì gửi nấy), get/set dùng số kiểu máy "1234.5".
    // Khi có locale: đang gõ thì KHÔNG viết lại chữ; rời ô / Enter thì viết lại dạng chuẩn có phân cách
    // để người dùng thấy ngay giá trị được hiểu. Sai dạng hoặc thừa số lẻ: giữ nguyên chữ, thêm
    // is-invalid + setCustomValidity (form không gửi được), không tự cắt hay làm tròn.
    // Đọc/ghi GIÁ TRỊ SỐ qua HubNumber.get(el) / HubNumber.set(el, v), không Number(el.value).
    // Bắt sự kiện ở document nên ô sinh bằng JS cũng tự chạy, không cần init.
    const HubNumber = {
        maxDec(el) {
            const d = parseInt(el.dataset.hubNumber, 10);
            return Number.isNaN(d) ? 2 : d;
        },
        /** Đọc ô: { value: số | null, text: số kiểu máy, error: "" | thông báo lỗi tiếng Việt }. */
        check(el) {
            const name = localeName();
            const rules = name ? NUMBER_LOCALES[name] : null;
            const read = readNumber(el.value, rules);
            const bad = (error) => ({ value: null, text: "", error });
            if (!read) {
                return bad(`Số không hợp lệ. Ví dụ đúng: ${name ? HubFmt.decimal("1234.5", 1, name) : "1234.5"}`);
            }
            if (read.text === "") return { value: null, text: "", error: "" };
            const max = HubNumber.maxDec(el);
            if (rules && read.places > max) {
                return bad(max <= 0 ? "Chỉ nhập số nguyên." : `Tối đa ${max} chữ số thập phân.`);
            }
            const n = Number(read.text);
            return Number.isFinite(n) ? { value: n || 0, text: read.text, error: "" } : bad("Số quá lớn.");
        },
        /** Giá trị số của ô; ô trống / sai dạng / không có ô → null. */
        get(el) { return el ? HubNumber.check(el).value : null; },
        /** Gán số (hoặc chuỗi số kiểu máy "1234.5"; null/"" = xóa trống). Không bắn sự kiện input. */
        set(el, v) {
            if (!el) return;
            const name = localeName();
            if (name) el.value = HubFmt.decimal(v, HubNumber.maxDec(el), name);
            else el.value = decParts(v) ? String(v).trim() : "";
            HubNumber.mark(el, "");
        },
        /** Đặt / xóa trạng thái lỗi của ô. */
        mark(el, error) {
            if (el.setCustomValidity) el.setCustomValidity(error);
            if (el.classList) ["is-invalid", "hub-number-invalid"].forEach((c) => el.classList.toggle(c, !!error));
        },
        /** Gõ xong: viết lại dạng chuẩn, hoặc đánh dấu lỗi và giữ nguyên chữ. Trả false nếu sai.
         *  Không khai locale thì không làm gì (luôn true). */
        commit(el) {
            const name = localeName();
            if (!el || !name) return true;
            const r = HubNumber.check(el);
            if (!r.error) {
                const out = r.text === "" ? "" : HubFmt.decimal(r.text, HubNumber.maxDec(el), name);
                if (el.value !== out) el.value = out;
            }
            HubNumber.mark(el, r.error);
            return !r.error;
        },
        /** Đang gõ: không đổi chữ; chặn gửi form khi đang sai, gỡ viền đỏ ngay khi đã đúng. */
        onInput(el) {
            if (!localeName()) return;
            const { error } = HubNumber.check(el);
            if (el.setCustomValidity) el.setCustomValidity(error);
            if (!error && el.classList) el.classList.remove("is-invalid", "hub-number-invalid");
        },
    };
    const isNumberInput = (el) => !!(el && el.matches && el.matches("[data-hub-number]"));
    // Pha capture: xử lý xong TRƯỚC khi handler của trang đọc giá trị (và trước khi Enter gửi form).
    document.addEventListener("input", (ev) => { if (isNumberInput(ev.target)) HubNumber.onInput(ev.target); }, true);
    document.addEventListener("change", (ev) => { if (isNumberInput(ev.target)) HubNumber.commit(ev.target); }, true);
    document.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && !ev.isComposing && isNumberInput(ev.target)) HubNumber.commit(ev.target);
    }, true);
    // Nút reset của form trả ô về giá trị gốc: bỏ lỗi cũ, kiểm lại.
    document.addEventListener("reset", (ev) => {
        const form = ev.target;
        setTimeout(() => {
            if (!form.querySelectorAll) return;
            form.querySelectorAll("[data-hub-number]").forEach((el) => { HubNumber.mark(el, ""); HubNumber.onInput(el); });
        }, 0);
    }, true);

    // Chọn số dòng/trang ở thanh phân trang (hub_ui/pagination.html, pg_sizes):
    // đổi param số dòng, bỏ param trang (về trang 1), giữ các tham số lọc khác.
    document.addEventListener("change", (ev) => {
        const sel = ev.target.closest && ev.target.closest("select[data-hub-page-size]");
        if (!sel) return;
        const url = new URL(window.location.href);
        url.searchParams.set(sel.name, sel.value);
        url.searchParams.delete(sel.dataset.hubPageSize || "page");
        window.location.href = url.toString();
    });

    // ---------------------------------------------------------------- HubPager
    // Phân trang phía client cho danh sách dựng bằng JS. Cùng markup/class với hub_ui/pagination.html
    // nên trông y hệt bản server. Không dùng data-hub-page-size (đó là handler đổi URL của bản server).
    //   const pager = HubPager.attach(el, {total, pageSize: 50, page: 1, sizes: [50, 100, 300],
    //                                      onChange({page, pageSize}) { render(); }});
    //   pager.set(total, page?)   // báo tổng mới (vd sau khi lọc); page mặc định giữ trang hiện tại
    const HubPager = {
        /** Phép tính trang (thuần, test được): {pages, page, from, to, offset, total, pageSize}.
         *  from/to đếm từ 1 (0/0 khi rỗng); offset = số dòng bỏ qua (dùng cho slice). */
        range(total, pageSize, page) {
            total = Math.max(0, Math.floor(Number(total)) || 0);
            pageSize = Math.max(1, Math.floor(Number(pageSize)) || 1);
            const pages = Math.max(1, Math.ceil(total / pageSize));
            page = Math.min(pages, Math.max(1, Math.floor(Number(page)) || 1));
            const offset = (page - 1) * pageSize;
            return {
                total, pageSize, pages, page, offset,
                from: total ? offset + 1 : 0, to: Math.min(total, offset + pageSize),
            };
        },
        /** Dãy số trang rút gọn, cùng thuật toán Paginator.get_elided_page_range (3 mỗi bên, 2 ở đầu/cuối);
         *  "…" là chuỗi. */
        pageList(page, pages, onEachSide = 3, onEnds = 2) {
            const rng = (a, b) => { const o = []; for (let i = a; i <= b; i++) o.push(i); return o; };
            if (pages <= (onEachSide + onEnds) * 2) return rng(1, pages);
            let out = [];
            if (page > 1 + onEachSide + onEnds + 1) out = rng(1, onEnds).concat(["…"], rng(page - onEachSide, page));
            else out = rng(1, page);
            if (page < pages - onEachSide - onEnds - 1) {
                out = out.concat(rng(page + 1, page + onEachSide), ["…"], rng(pages - onEnds + 1, pages));
            } else out = out.concat(rng(page + 1, pages));
            return out;
        },
        /** HTML thanh phân trang (rỗng khi chỉ có một trang và không cần chọn số dòng). */
        html(r, sizes) {
            const E = HubFmt.escapeHtml;
            sizes = sizes || [];
            if (!(r.pages > 1 || (sizes.length && r.total > sizes[0]))) return "";
            const item = (target, label, aria, disabled) => `<li class="page-item${disabled ? " disabled" : ""}">`
                + `<a class="page-link" href="#" data-page="${disabled ? "" : target}" aria-label="${aria}">${label}</a></li>`;
            const first = r.page <= 1, last = r.page >= r.pages;
            const nums = HubPager.pageList(r.page, r.pages).map((n) => (n === "…"
                ? '<li class="page-item disabled"><span class="page-link">…</span></li>'
                : `<li class="page-item${n === r.page ? " active" : ""}"><a class="page-link" href="#" data-page="${n}">${n}</a></li>`));
            const sizeSel = sizes.length
                ? ` · <label>Hiển thị</label> <select data-combobox data-hub-pager-size class="form-select form-select-sm w-auto">`
                    + sizes.map((n) => `<option value="${E(n)}"${n === r.pageSize ? " selected" : ""}>${E(n)}</option>`).join("")
                    + `</select> <span>dòng/trang</span>`
                : "";
            return `<nav class="d-flex align-items-center justify-content-between flex-wrap gap-2 mt-2 small" aria-label="Phân trang">`
                + `<span class="text-muted hub-inline-actions">Trang ${r.page}/${r.pages} · ${r.from}–${r.to} / ${r.total} dòng${sizeSel}</span>`
                + `<ul class="pagination pagination-sm mb-0">`
                + item(1, "«", "Trang đầu", first) + item(r.page - 1, "‹", "Trang trước", first)
                + nums.join("")
                + item(r.page + 1, "›", "Trang sau", last) + item(r.pages, "»", "Trang cuối", last)
                + `</ul></nav>`;
        },
        attach(container, opts) {
            opts = opts || {};
            const sizes = (opts.sizes || []).map(Number).filter((n) => n > 0);
            const state = {
                total: Number(opts.total) || 0,
                pageSize: Number(opts.pageSize) || sizes[0] || 50,
                page: Number(opts.page) || 1,
            };
            function draw() {
                const r = HubPager.range(state.total, state.pageSize, state.page);
                state.page = r.page;
                container.innerHTML = HubPager.html(r, sizes);
                const sel = container.querySelector("select[data-hub-pager-size]");
                if (sel && window.SearchCombobox) window.SearchCombobox.enhance(sel);
                return r;
            }
            function notify() { if (opts.onChange) opts.onChange({ page: state.page, pageSize: state.pageSize }); }
            container.addEventListener("click", (ev) => {
                const a = ev.target.closest && ev.target.closest("a[data-page]");
                if (!a) return;
                ev.preventDefault();
                const target = Number(a.dataset.page);
                if (!target || target === state.page) return;
                state.page = target;
                draw();
                notify();
            });
            container.addEventListener("change", (ev) => {
                const sel = ev.target.closest && ev.target.closest("select[data-hub-pager-size]");
                if (!sel) return;
                state.pageSize = Number(sel.value) || state.pageSize;
                state.page = 1;
                draw();
                notify();
            });
            draw();
            return {
                set(total, page) {
                    state.total = Number(total) || 0;
                    if (page != null) state.page = Number(page) || 1;
                    return draw();
                },
                get() { return HubPager.range(state.total, state.pageSize, state.page); },
            };
        },
    };

    // --------------------------------------------------------------- HubPeriod
    const HubPeriod = {
        /** Chuỗi tóm tắt kỳ đang chọn (cho chip): "Tháng 9/2026" | "01/09/26 → 30/09/26" | "04/09/26". */
        describe(root) {
            const mode = root.dataset.hubPeriod;
            if (mode === "month") {
                const m = root.querySelector("[data-period-month]"), y = root.querySelector("[data-period-year]");
                return m && y && m.value ? `Tháng ${m.value}/${y.value}` : "";
            }
            if (mode === "day") {
                const v = root.querySelector("[data-period-value], input[type=date]");
                return v && v.value ? HubFmt.date2(v.value) : "";
            }
            const f = root.querySelector("[data-period-from]"), t = root.querySelector("[data-period-to]");
            const a = f && f.value ? HubFmt.date2(f.value) : "", b = t && t.value ? HubFmt.date2(t.value) : "";
            return a || b ? `${a} → ${b}` : "";
        },
        /** Tính [from, to] cho preset. now = Date hiện tại. */
        preset(val, now = new Date()) {
            const y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
            const day = (dd) => new Date(y, m, d + dd);
            const dow = now.getDay() || 7;   // Thứ 2 = 1 ... CN = 7
            const q = Math.floor(m / 3);
            const map = {
                today: [now, now],
                yesterday: [day(-1), day(-1)],
                last7: [day(-6), now],
                last30: [day(-29), now],
                this_week: [day(-dow + 1), now],
                last_week: [day(-dow - 6), day(-dow)],
                this_month: [new Date(y, m, 1), new Date(y, m + 1, 0)],
                last_month: [new Date(y, m - 1, 1), new Date(y, m, 0)],
                this_quarter: [new Date(y, q * 3, 1), new Date(y, q * 3 + 3, 0)],
                last_quarter: [new Date(y, q * 3 - 3, 1), new Date(y, q * 3, 0)],
                this_year: [new Date(y, 0, 1), new Date(y, 11, 31)],
                last_year: [new Date(y - 1, 0, 1), new Date(y - 1, 11, 31)],
            };
            if (map[val]) return map[val];
            const mm = /^month_(\d{4})_(\d{1,2})$/.exec(val);
            if (mm) return [new Date(+mm[1], +mm[2] - 1, 1), new Date(+mm[1], +mm[2], 0)];
            return null;
        },
        init(root) {
            if (!root || root.__hubInit) return;
            root.__hubInit = true;
            const mode = root.dataset.hubPeriod || "range";
            const fire = () => {
                const form = root.dataset.submit ? document.getElementById(root.dataset.submit) : root.closest("form");
                if (root.dataset.callback && typeof window[root.dataset.callback] === "function") {
                    window[root.dataset.callback]();
                } else if (form && root.dataset.submit !== undefined && form.requestSubmit) {
                    form.requestSubmit();
                } else if (form && form.hasAttribute("data-autosubmit") && form.requestSubmit) {
                    form.requestSubmit();
                }
                root.dispatchEvent(new CustomEvent("hub:period", { bubbles: true }));
            };
            if (mode === "month") HubPeriod.initMonth(root, fire);
            else if (mode === "day") HubPeriod.initDay(root, fire);
            else HubPeriod.initRange(root, fire);
        },
        fillMonthYear(root) {
            const now = new Date();
            const mSel = root.querySelector("[data-period-month]");
            const ySel = root.querySelector("[data-period-year]");
            if (mSel && !mSel.options.length) {
                const cur = Number(mSel.dataset.value) || now.getMonth() + 1;
                for (let i = 1; i <= 12; i++) {
                    const o = new Option("Tháng " + i, String(i), false, i === cur);
                    mSel.add(o);
                }
            }
            if (ySel && !ySel.options.length) {
                const cur = Number(ySel.dataset.value) || now.getFullYear();
                const from = Math.min(Number(ySel.dataset.from) || now.getFullYear() - 5, cur);
                const to = Math.max(Number(ySel.dataset.to) || now.getFullYear() + 1, cur);
                for (let yy = from; yy <= to; yy++) ySel.add(new Option(String(yy), String(yy), false, yy === cur));
            }
        },
        initMonth(root, fire) {
            HubPeriod.fillMonthYear(root);
            const mSel = root.querySelector("[data-period-month]");
            const ySel = root.querySelector("[data-period-year]");
            const shift = (delta) => {
                let m = Number(mSel.value) + delta, y = Number(ySel.value);
                if (m < 1) { m = 12; y -= 1; } else if (m > 12) { m = 1; y += 1; }
                if (!Array.from(ySel.options).some((o) => o.value === String(y))) ySel.add(new Option(String(y), String(y)));
                mSel.value = String(m); ySel.value = String(y);
                fire();
            };
            root.querySelector("[data-period-prev]")?.addEventListener("click", () => shift(-1));
            root.querySelector("[data-period-next]")?.addEventListener("click", () => shift(1));
            mSel?.addEventListener("change", fire);
            ySel?.addEventListener("change", fire);
        },
        initDay(root, fire) {
            const inp = root.querySelector("[data-period-value], input[type=date]");
            if (!inp) return;
            const shift = (delta) => {
                const d = inp.value ? new Date(inp.value + "T00:00:00") : new Date();
                d.setDate(d.getDate() + delta);
                HubDate.set(inp, HubFmt.isoDate(d), true);
                fire();
            };
            root.querySelector("[data-period-prev]")?.addEventListener("click", () => shift(-1));
            root.querySelector("[data-period-next]")?.addEventListener("click", () => shift(1));
            inp.addEventListener("change", fire);
        },
        initRange(root, fire) {
            const quick = root.querySelector("[data-period-quick]");
            const from = root.querySelector("[data-period-from]");
            const to = root.querySelector("[data-period-to]");
            if (quick) {
                const months = Number(root.dataset.months || 12);
                const now = new Date();
                for (let i = 1; i <= months; i++) {
                    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
                    const mm = String(d.getMonth() + 1).padStart(2, "0");
                    quick.add(new Option(`Tháng ${mm}/${d.getFullYear()}`, `month_${d.getFullYear()}_${mm}`));
                }
                quick.addEventListener("change", () => {
                    const r = HubPeriod.preset(quick.value);
                    if (!r) return;
                    if (from) HubDate.set(from, HubFmt.isoDate(r[0]), true);
                    if (to) HubDate.set(to, HubFmt.isoDate(r[1]), true);
                    fire();
                });
            }
            [from, to].forEach((el) => el && el.addEventListener("change", () => {
                if (quick) quick.value = "";
                if (from && to && from.value && to.value && from.value > to.value) {
                    // Từ > Đến: hoán đổi thay vì báo lỗi
                    const t = from.value; HubDate.set(from, to.value, true); HubDate.set(to, t, true);
                }
            }));
        },
    };

    // ---------------------------------------------------------------- HubTable
    const HubTable = {
        init(wrap) {
            if (!wrap || wrap.__hubInit) return;
            wrap.__hubInit = true;
            const table = wrap.querySelector("table");
            if (table) {
                table.classList.add("hub-table");
                if (table.querySelector("th[data-sort]")) HubTable.sortable(table);
            }
            if (wrap.dataset.fit !== "off") HubTable.fit(wrap);
        },
        /** Bảng cao vừa phần viewport còn lại (trừ phần dưới bảng: data-fit-bottom px, mặc định 16). */
        fit(wrap) {
            if (!wrap || wrap.dataset.fit === "off") return;
            const bottom = Number(wrap.dataset.fitBottom || 16);
            const top = wrap.getBoundingClientRect().top + window.scrollY;
            const h = window.innerHeight - top - bottom;
            wrap.style.maxHeight = Math.max(h, 240) + "px";
        },
        fitAll() { document.querySelectorAll("[data-hub-table]").forEach((w) => HubTable.fit(w)); },
        /** Spinner đang tải trên .hub-table-wrap, hoặc vùng bất kỳ có class hub-loading (kèm chữ "Đang tải..."). */
        loading(wrap, on = true) {
            if (typeof wrap === "string") wrap = document.getElementById(wrap) || document.querySelector(wrap);
            if (wrap) wrap.classList.toggle("is-loading", !!on);
        },
        /** HTML một dòng empty-state để đổ vào tbody. */
        emptyRow(colspan, title = "Không có dữ liệu", text = "", icon = "bi-inbox") {
            return `<tr class="hub-empty-row"><td colspan="${colspan}"><div class="hub-empty">`
                + `<i class="bi ${icon}"></i><h2>${HubFmt.escapeHtml(title)}</h2>`
                + (text ? `<p>${HubFmt.escapeHtml(text)}</p>` : "") + `</div></td></tr>`;
        },
        empty(tbody, colspan, title, text, icon) {
            if (typeof tbody === "string") tbody = document.getElementById(tbody) || document.querySelector(tbody);
            if (tbody) tbody.innerHTML = HubTable.emptyRow(colspan, title, text, icon);
        },
        /** Sort client theo th[data-sort="text|num|date"]; giá trị lấy từ td[data-value] nếu có.
         *  num: data-value là số kiểu máy ("32.5", dấu "." là thập phân). Chữ trong ô (và data-value không
         *  phải số kiểu máy): có locale thì đọc như HubGrid ("32.5" ở vi-VN là 32,5, bỏ qua đơn vị);
         *  không khai thì như 1.3.1 (mọi "." là hàng nghìn). */
        sortable(table) {
            const ths = Array.from(table.querySelectorAll("thead th[data-sort]"));
            ths.forEach((th) => th.addEventListener("click", () => {
                const type = th.dataset.sort || "text";
                const dir = th.classList.contains("asc") ? "desc" : "asc";
                ths.forEach((t) => t.classList.remove("asc", "desc"));
                th.classList.add(dir);
                const col = Array.from(th.parentNode.children).indexOf(th);
                const tbody = table.tBodies[0];
                const rows = Array.from(tbody.rows).filter((r) => !r.classList.contains("hub-empty-row"));
                const val = (r) => {
                    const td = r.cells[col]; if (!td) return "";
                    const raw = td.dataset.value !== undefined ? td.dataset.value : td.textContent.trim();
                    if (type === "num") {
                        let n = td.dataset.value !== undefined ? Number(raw) : NaN;
                        if (Number.isNaN(n)) {
                            const name = localeName();
                            n = name ? readDisplayed(raw, NUMBER_LOCALES[name])
                                : Number(String(raw).replace(/\./g, "").replace(",", "."));
                        }
                        return n || 0;
                    }
                    if (type === "date") { const p = raw.split("/"); return p.length === 3 ? `${p[2]}-${p[1]}-${p[0]}` : raw; }
                    return HubFmt.stripVN(raw);
                };
                rows.sort((a, b) => {
                    const x = val(a), y = val(b);
                    const c = typeof x === "number" ? x - y : String(x).localeCompare(String(y));
                    return dir === "asc" ? c : -c;
                });
                rows.forEach((r) => tbody.appendChild(r));
            }));
        },
    };

    // ---------------------------------------------------------------- HubFrame
    // Trạng thái chờ của iframe là ảnh NỀN của chính nó. Không bọc, di chuyển hay tạo lại iframe và không
    // đụng src: di chuyển iframe là tải lại, mà URL mở ứng dụng có thể chỉ dùng được một lần.
    // Không cần hub-ui.css hay Bootstrap.
    const HubFrame = (function () {
        const SVG = '<svg xmlns="http://www.w3.org/2000/svg" id="hub-frame" width="120" height="60">' +
            '<g fill="none" stroke-width="3"><circle cx="60" cy="20" r="14" stroke="#ced4da"/>' +
            '<path d="M60 6a14 14 0 0 1 14 14" stroke="#6c757d" stroke-linecap="round">' +
            '<animateTransform attributeName="transform" type="rotate" from="0 60 20" to="360 60 20" ' +
            'dur="0.8s" repeatCount="indefinite"/></path></g>' +
            '<text x="60" y="54" text-anchor="middle" font-family="system-ui,sans-serif" font-size="13" ' +
            'fill="#6c757d">Đang tải…</text></svg>';
        const IMAGE = `url("data:image/svg+xml;charset=utf-8,${encodeURIComponent(SVG)}")`;
        const MARK = encodeURIComponent('id="hub-frame"');
        const PROPS = ["backgroundImage", "backgroundRepeat", "backgroundPosition"];
        const saved = new WeakMap(); // iframe → giá trị style trước khi đặt spinner
        const ours = (frame) => frame.style.backgroundImage.includes(MARK);

        function apply(frame) {
            if (frame.getAttribute("data-hub-frame") === "off") return;
            if (ours(frame)) { // bản sao (cloneNode) của iframe đang chờ mang theo style của spinner
                if (!saved.has(frame)) saved.set(frame, ["", "", ""]);
                return;
            }
            if (!["", "none", "initial"].includes(frame.style.backgroundImage)) return; // trang có ảnh nền riêng
            saved.set(frame, PROPS.map((p) => frame.style[p]));
            frame.style.backgroundImage = IMAGE;
            frame.style.backgroundRepeat = "no-repeat";
            frame.style.backgroundPosition = "center center";
        }

        function clear(frame) {
            const before = saved.get(frame);
            if (!before) return;
            saved.delete(frame);
            if (ours(frame)) PROPS.forEach((p, i) => { frame.style[p] = before[i]; });
        }

        /** false: `load` của trang trắng ban đầu (chưa có src), script có thể gán src sau. */
        function hasDocument(frame) {
            if (frame.hasAttribute("srcdoc")) return true;
            const src = (frame.getAttribute("src") || "").trim();
            if (src && !/^about:blank/i.test(src)) return true;
            // Không có src nhưng vẫn có thể đã nhận trang, vd <form target="tên iframe">.
            try {
                return !!frame.contentWindow && !/^about:blank/.test(frame.contentWindow.location.href);
            } catch (e) { return true; } // khác origin
        }

        function start() {
            if (typeof MutationObserver !== "function" || !document.documentElement) return;
            // `load` không nổi bọt: nghe ở pha capture nên không lỡ iframe nào, kể cả chèn sau.
            document.addEventListener("load", (ev) => {
                const el = ev.target;
                if (el && el.nodeName === "IFRAME" && hasDocument(el)) clear(el);
            }, true);
            new MutationObserver((records) => records.forEach((r) => r.addedNodes.forEach((node) => {
                if (node.nodeName === "IFRAME") apply(node);
                else if (node.querySelectorAll) node.querySelectorAll("iframe").forEach(apply);
            }))).observe(document.documentElement, { childList: true, subtree: true });
            // Iframe có trước script: trang đã tải xong thì để yên; chưa xong thì có thể nó đã load rồi,
            // nên đến `load` của trang là bỏ spinner (trừ iframe lazy, chưa chắc đã tải).
            if (document.readyState === "complete") return;
            const early = Array.from(document.querySelectorAll("iframe"));
            early.forEach(apply);
            window.addEventListener("load", () => early.forEach((el) => {
                if (el.getAttribute("loading") !== "lazy" && hasDocument(el)) clear(el);
            }));
        }

        start();
        return { apply, clear };
    })();

    // --------------------------------------------------------------- HubConfirm
    // Thay confirm() native bằng UIDialog cho (1) htmx hx-confirm và (2) form/nút submit có data-hub-confirm.
    // Không có UIDialog thì htmx giữ confirm() native của nó; form dùng window.confirm. Biến thể và chữ nút:
    // data-hub-confirm-variant (info|success|warning|danger) và data-hub-confirm-ok, đặt trên chính phần tử.
    const HubConfirm = (function () {
        const HTMX_ATTRS = ["hx-get", "hx-post", "hx-put", "hx-patch", "hx-delete"];
        const confirmed = new WeakSet();   // form vừa được xác nhận: lần submit kế tiếp đi thẳng (một lần)
        const asking = new WeakSet();      // form đang hiện dialog (không hỏi chồng)

        function options(els, fallbackVariant) {
            const out = { variant: fallbackVariant };
            els.forEach((el) => {
                if (!el || !el.getAttribute) return;
                if (el.getAttribute("data-hub-confirm-variant")) out.variant = el.getAttribute("data-hub-confirm-variant");
                if (el.getAttribute("data-hub-confirm-ok")) out.okText = el.getAttribute("data-hub-confirm-ok");
            });
            return out;
        }

        /** Sự kiện htmx:confirm: hỏi bằng UIDialog, đồng ý thì htmx gửi request (issueRequest(true)); nút
         *  chờ (HubBusy) tới htmx:afterRequest của chính phần tử đó. */
        function onHtmx(evt) {
            const d = evt.detail;
            if (!d || !d.question || !window.UIDialog) return;
            evt.preventDefault();
            const elt = d.elt;
            UIDialog.confirm(d.question, options([elt], "warning")).then((ok) => {
                if (!ok) return;
                if (elt && window.HubBusy && elt.addEventListener) {
                    HubBusy.set(elt, true);
                    elt.addEventListener("htmx:afterRequest", () => HubBusy.set(elt, false), { once: true });
                }
                d.issueRequest(true);
            });
        }

        /** Form hoặc nút submit có data-hub-confirm="câu hỏi" (nút thắng form). Chạy ở pha capture, trước mọi
         *  handler khác (kể cả data-hub-busy-submit): đồng ý thì gửi lại bằng requestSubmit(nút) để name=value
         *  của nút đi cùng; handler khác chỉ thấy lần gửi đã xác nhận. Form htmx (hx-post...) dùng hx-confirm. */
        function onSubmit(ev) {
            const form = ev.target;
            if (!form || form.nodeName !== "FORM") return;
            if (confirmed.has(form)) { confirmed.delete(form); return; }
            if (HTMX_ATTRS.some((a) => form.hasAttribute(a))) return;
            let button = ev.submitter || null;
            if (button && button.form !== form) button = null;
            const owner = button && button.hasAttribute("data-hub-confirm") ? button
                : form.hasAttribute("data-hub-confirm") ? form : null;
            const question = owner && owner.getAttribute("data-hub-confirm");
            if (!question) return;
            if (!window.UIDialog) {
                if (!window.confirm(question)) ev.preventDefault();
                return;
            }
            ev.preventDefault();
            ev.stopImmediatePropagation();
            if (asking.has(form)) return;
            asking.add(form);
            UIDialog.confirm(question, options([form, button], "danger")).then((ok) => {
                asking.delete(form);
                if (ok) resubmit(form, button);
            }, () => asking.delete(form));
        }

        function resubmit(form, button) {
            confirmed.add(form);
            try {
                if (typeof form.requestSubmit === "function") {
                    // submit phát đồng bộ; form không hợp lệ thì không có submit → bỏ cờ để lần sau vẫn hỏi.
                    form.requestSubmit(button || undefined);
                    confirmed.delete(form);
                    return;
                }
                if (button && button.name) {   // trình duyệt cũ: mang name=value của nút bằng ô ẩn
                    const hidden = document.createElement("input");
                    hidden.type = "hidden"; hidden.name = button.name; hidden.value = button.value;
                    form.appendChild(hidden);
                }
                confirmed.delete(form);
                form.submit();
            } catch (e) {
                confirmed.delete(form);
                throw e;
            }
        }

        if (typeof document !== "undefined" && document.addEventListener) {
            document.addEventListener("htmx:confirm", onHtmx);
            document.addEventListener("submit", onSubmit, true);
        }
        return { onHtmx, onSubmit };
    })();

    // ------------------------------------------------------------ Khởi tạo
    function boot() {
        // Nút [data-hub-delete]: xóa bản ghi theo data-attribute (xem HubApi.deleteItem).
        document.addEventListener("click", (ev) => {
            const btn = ev.target.closest("[data-hub-delete]");
            if (!btn) return;
            ev.preventDefault();
            HubApi.deleteItem(btn.dataset.hubDelete, {
                confirm: btn.dataset.confirm, success: btn.dataset.success, rowId: btn.dataset.row, button: btn,
            });
        });
        HubDate.boot();
        // Giá trị server điền sẵn mà sai dạng: đánh dấu ngay (không viết lại chữ).
        if (localeName()) {
            document.querySelectorAll("[data-hub-number]").forEach((el) => {
                const { error } = HubNumber.check(el);
                if (error) HubNumber.mark(el, error);
            });
        }
        document.querySelectorAll("[data-hub-period]").forEach((el) => HubPeriod.init(el));
        document.querySelectorAll("[data-hub-filterbar]").forEach((el) => HubFilterBar.init(el));
        document.querySelectorAll("[data-hub-table]").forEach((el) => HubTable.init(el));
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
    let resizeTimer = null;
    // HubLazyRows: lazy loading ahead of the end of a long list. Watches the row `prefetchRows` from the
    // bottom (not the last one) so the next chunk is already on its way when the user gets near the end.
    //   const lazy = HubLazyRows.attach({
    //       list: tbody, row: "tr.row-link", scroller: ".table-responsive",
    //       hasMore: () => more, load: () => fetchNextChunk().then(() => lazy.observe()),
    //   });
    //   lazy.observe();   // call after every change of the rows (first page, appended chunk, reload)
    // `scroller` is a selector (an ancestor of `list`, else a descendant): when the match really scrolls (overflow-y auto/scroll) it is the observer
    // root, else the viewport is (a page that scrolls as a whole, e.g. phones). Defaults: 15 rows, "600px 0px".
    const HubLazyRows = {
        attach(opts) {
            const o = Object.assign({ row: "tr", prefetchRows: 15, margin: "600px 0px", scroller: null }, opts || {});
            let io = null;
            const disconnect = () => { if (io) { io.disconnect(); io = null; } };
            const root = () => {
                const box = o.scroller ? (o.list.closest(o.scroller) || o.list.querySelector(o.scroller)) : null;
                return box && /(auto|scroll)/.test(window.getComputedStyle(box).overflowY) ? box : null;
            };
            const observe = () => {
                disconnect();
                if (typeof IntersectionObserver === "undefined" || !o.hasMore()) return;
                const rows = o.list.querySelectorAll(o.row);
                if (!rows.length) return;
                io = new IntersectionObserver((entries) => {
                    if (entries.some((e) => e.isIntersecting)) o.load();
                }, { root: root(), rootMargin: o.margin });
                io.observe(rows[Math.max(0, rows.length - o.prefetchRows)]);
            };
            return { observe, disconnect };
        },
    };

    window.addEventListener("resize", () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
            document.querySelectorAll("[data-hub-filterbar]").forEach((el) => HubFilterBar.layout(el));
            HubTable.fitAll();
        }, 120);
    });

    window.HubFmt = HubFmt;
    window.HubState = HubState;
    window.HubTabs = HubTabs;
    window.HubApi = HubApi;
    window.HubDom = HubDom;
    window.HubFilterBar = HubFilterBar;
    window.HubPeriod = HubPeriod;
    window.HubDate = HubDate;
    window.HubNumber = HubNumber;
    window.HubTable = HubTable;
    window.HubPager = HubPager;
    window.HubFrame = HubFrame;
    window.HubBusy = HubBusy;
    window.HubConfirm = HubConfirm;
    window.HubLazyRows = HubLazyRows;
})();
