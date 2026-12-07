/* ==========================================================================
   HubGrid + HubDateRange (hub-ui 1.0.0) - standalone, does NOT need hub-ui.js.
   Uses window.HubFmt (stripVN / escapeHtml) when present, else an identical internal fallback.

   HubGrid: declarative column filters / sort / column chooser on top of an existing <table>.
   Columns are read from the FIRST `thead tr` (not the filter row) of the table inside the root.
   Assumptions: ONE header row, no colspan in thead and in tbody data rows (tfoot may use colspan).
   Per <th>: data-key, data-filter (text|number|select|date|daterange|datetimerange), data-param,
   data-param-from, data-param-to, data-param-op, data-ops, data-options, data-all-label,
   data-all-value, data-placeholder, data-sort (text|num|date), data-hide="no", data-hidden,
   data-rownum, data-value (initial filter; ranges: "from|to").
   Cell value for client filter/sort: td.dataset.value, else trimmed textContent.
   Numbers: text people see or type is Vietnamese ("250.000" = 250000); machine values (td/th data-value,
   URL params, setFilter) follow Number() ("1.234" = 1.234).
   Rows with class hub-empty-row or attribute data-hub-grid-skip are ignored.
   ========================================================================== */
(function () {
    "use strict";

    const G = typeof window !== "undefined" ? window : globalThis;
    const HAS_DOM = typeof document !== "undefined";

    // ------------------------------------------------------------------ helpers
    function stripVN(s) {
        const f = G.HubFmt;
        if (f && typeof f.stripVN === "function") return f.stripVN(s);
        return String(s == null ? "" : s).toLowerCase().normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
    }
    function esc(s) {
        const f = G.HubFmt;
        if (f && typeof f.escapeHtml === "function") return f.escapeHtml(s);
        return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;")
            .replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
    }
    // Decimal mark per locale (this file runs without hub-ui.js; a test compares with its NUMBER_LOCALES).
    const DECIMAL_MARKS = { "vi-VN": ",", "en-US": "." };
    /** Decimal mark of number text, from <html data-hub-locale>; undeclared or unknown: Vietnamese.
     *  Never the browser's locale. */
    function decimalMark() {
        const root = HAS_DOM ? document.documentElement : null;
        const name = root && root.getAttribute ? root.getAttribute("data-hub-locale") : null;
        return Object.prototype.hasOwnProperty.call(DECIMAL_MARKS, name) ? DECIMAL_MARKS[name] : ",";
    }
    /** Number as people see or type it: Vietnamese ("250.000" = 250000, "1.234,5" = 1234.5). A dot that
     *  cannot group thousands ("32.5", "0.125", "1234.567") is a decimal point. null if not numeric.
     *  On an en-US page the two marks swap roles. */
    function parseNum(s) {
        if (typeof s === "number") return isFinite(s) ? s : null;
        let t = String(s == null ? "" : s).replace(/[^\d.,\-]/g, "");
        if (decimalMark() === ".") t = t.replace(/[.,]/g, (c) => (c === "." ? "," : "."));
        if (!t) return null;
        if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
        else if (/^-?[1-9]\d{0,2}(\.\d{3})+$/.test(t) || (t.match(/\./g) || []).length > 1) t = t.replace(/\./g, "");
        if (!/^-?(\d+\.?\d*|\.\d+)$/.test(t)) return null;
        const n = Number(t);
        return isFinite(n) ? n : null;
    }
    /** Machine value (data-value, URL param, setFilter): Number(); anything else is read as visible text. */
    function machineNum(s) {
        const t = String(s == null ? "" : s).trim();
        const n = t === "" ? NaN : Number(t);
        return isFinite(n) ? n : parseNum(t);
    }
    /** Machine value -> filter-box text with the same meaning for parseNum ("1.234" -> "1,234"). */
    function asTyped(s) {
        const n = machineNum(s);
        return n === null || n === parseNum(s) ? s : String(n).replace(".", decimalMark());
    }
    /** Filter-box text -> state value that setFilter reads the same way ("250.000" -> "250000"). */
    function asState(s) {
        const n = parseNum(s);
        return n === null || n === machineNum(s) ? s : String(n);
    }
    const pad = (n, l) => String(n).padStart(l || 2, "0");
    const isoOf = (d) => pad(d.getFullYear(), 4) + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
    function validYMD(y, m, d) {
        return y >= 1000 && m >= 1 && m <= 12 && d >= 1 && d <= new Date(y, m, 0).getDate();
    }
    /** "dd/mm/yyyy[ HH:mm[:ss]]" -> "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM:SS"; null when invalid. */
    function parseDateText(text) {
        const m = String(text == null ? "" : text).trim()
            .match(/^(\d{1,2})[\/.\-](\d{1,2})[\/.\-](\d{4})(?:[ T]+(\d{1,2}):(\d{2})(?::(\d{2}))?)?$/);
        if (!m) return null;
        const d = +m[1], mo = +m[2], y = +m[3];
        if (!validYMD(y, mo, d)) return null;
        const date = pad(y, 4) + "-" + pad(mo) + "-" + pad(d);
        if (m[4] == null) return date;
        const hh = +m[4], mm = +m[5], ss = m[6] == null ? 0 : +m[6];
        if (hh > 23 || mm > 59 || ss > 59) return null;
        return date + "T" + pad(hh) + ":" + pad(mm) + ":" + pad(ss);
    }
    /** Any ISO / dd/mm/yyyy text -> {d: "YYYY-MM-DD", t: "HH:MM:SS" | null}; null if unreadable. */
    function norm(s) {
        s = String(s == null ? "" : s).trim();
        const m = s.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?/);
        if (!m) {
            const p = parseDateText(s);
            return p ? norm(p) : null;
        }
        return { d: m[1] + "-" + m[2] + "-" + m[3], t: m[4] != null ? m[4] + ":" + m[5] + ":" + (m[6] || "00") : null };
    }

    // ------------------------------------------------------------------ icons (inline SVG)
    const svg = (inner, size, extra) => `<svg viewBox="0 0 16 16" width="${size || 14}" height="${size || 14}" `
        + `fill="currentColor" aria-hidden="true" focusable="false" ${extra || ""}>${inner}</svg>`;
    const ICON = {
        sortNone: svg('<path d="M8 2.5l3.2 4.2H4.8z"/><path d="M8 13.5l-3.2-4.2h6.4z"/>', 12),
        sortAsc: svg('<path d="M8 2.5l4 4.6H9v6.4H7V7.1H4z"/>', 12),
        sortDesc: svg('<path d="M8 13.5l-4-4.6h3V2.5h2v6.4h3z"/>', 12),
        funnelX: svg('<path d="M1.5 2.5h12L9.2 8v4.4L6.4 13.8V8z"/><path d="M10.4 9.4l4 4m0-4l-4 4" fill="none" stroke="currentColor" stroke-width="1.5"/>', 14),
        funnel: svg('<path d="M1.5 2.5h13L9.6 8.3v4.6L6.4 14.3V8.3z"/>', 12),
        x: svg('<path d="M4.5 4.5l7 7m0-7l-7 7" fill="none" stroke="currentColor" stroke-width="1.6"/>', 12),
        gear: svg('<circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" stroke-width="2" '
            + 'stroke-dasharray="2.355 2.355"/><circle cx="8" cy="8" r="4.3" fill="none" stroke="currentColor" '
            + 'stroke-width="1.6"/>', 14),
        dots: svg('<circle cx="3" cy="8" r="1.4"/><circle cx="8" cy="8" r="1.4"/><circle cx="13" cy="8" r="1.4"/>', 14),
        check: svg('<path d="M3 8.5l3.2 3.2L13 4.8" fill="none" stroke="currentColor" stroke-width="1.8"/>', 12),
        up: svg('<path d="M3.5 10l4.5-4.5 4.5 4.5" fill="none" stroke="currentColor" stroke-width="1.6"/>', 10),
        down: svg('<path d="M3.5 6l4.5 4.5L12.5 6" fill="none" stroke="currentColor" stroke-width="1.6"/>', 10),
    };

    // ------------------------------------------------------------------ popover layer
    const Pop = {
        cur: null,
        last: null,
        _l: null,
        /** Open `content` (an element) in the shared layer under `anchor`; null when it was just toggled closed. */
        open(anchor, content, o) {
            o = o || {};
            const L = Pop.last;
            if (L && L.anchor === anchor && Date.now() - L.t < 350) { Pop.last = null; return null; }
            Pop.close(true);
            const el = document.createElement("div");
            el.className = "hub-pop " + (o.className || "");
            el.setAttribute("role", "dialog");
            el.appendChild(content);
            document.body.appendChild(el);
            const h = { el, anchor, content, owner: o.owner || null, onClose: o.onClose || null };
            Pop.cur = h;
            Pop.position();
            Pop._bind();
            return h;
        },
        close(noFocus) {
            const h = Pop.cur;
            if (!h) return;
            Pop.cur = null;
            Pop._unbind();
            if (h.content.parentNode === h.el) h.el.removeChild(h.content);
            if (h.el.parentNode) h.el.parentNode.removeChild(h.el);
            if (h.onClose) h.onClose();
            if (noFocus === "esc" && h.anchor && h.anchor.isConnected && typeof h.anchor.focus === "function") {
                h.anchor.focus();
            }
        },
        position() {
            const h = Pop.cur;
            if (!h) return;
            const r = h.anchor.getBoundingClientRect();
            const pw = h.el.offsetWidth, ph = h.el.offsetHeight;
            const vw = document.documentElement.clientWidth || G.innerWidth || 1024;
            const vh = G.innerHeight || document.documentElement.clientHeight || 768;
            let left = Math.max(8, Math.min(r.left, vw - pw - 8));
            let top = r.bottom + 4;
            if (top + ph > vh - 8) {
                if (r.top - ph - 4 >= 8) top = r.top - ph - 4;
                else top = Math.max(8, vh - ph - 8);
            }
            h.el.style.left = (left + (G.pageXOffset || 0)) + "px";
            h.el.style.top = (top + (G.pageYOffset || 0)) + "px";
        },
        _bind() {
            const down = (e) => {
                const h = Pop.cur;
                if (!h || h.el.contains(e.target)) return;
                if (h.anchor && h.anchor.contains(e.target)) Pop.last = { anchor: h.anchor, t: Date.now() };
                Pop.close(true);
            };
            const key = (e) => {
                if (e.key === "Escape" && Pop.cur) { e.stopPropagation(); e.preventDefault(); Pop.close("esc"); }
            };
            const scroll = (e) => {
                if (Pop.cur && e.target && e.target.nodeType === 1 && Pop.cur.el.contains(e.target)) return;
                Pop.close(true);
            };
            const resize = () => Pop.close(true);
            document.addEventListener("mousedown", down, true);
            document.addEventListener("keydown", key, true);
            document.addEventListener("scroll", scroll, true);
            G.addEventListener("resize", resize);
            Pop._l = { down, key, scroll, resize };
        },
        _unbind() {
            const l = Pop._l;
            if (!l) return;
            document.removeEventListener("mousedown", l.down, true);
            document.removeEventListener("keydown", l.key, true);
            document.removeEventListener("scroll", l.scroll, true);
            G.removeEventListener("resize", l.resize);
            Pop._l = null;
        },
    };

    // ------------------------------------------------------------------ HubDateRange
    function dmy(d) { return d.slice(8, 10) + "/" + d.slice(5, 7) + "/" + d.slice(0, 4); }
    function dm(d) { return d.slice(8, 10) + "/" + d.slice(5, 7); }

    /** Text for a (range) value: see README. */
    function formatRange(mode, from, to) {
        const f = from ? norm(from) : null, t = to ? norm(to) : null;
        if (mode === "date") return f ? dmy(f.d) : "";
        if (mode === "daterange") {
            if (f && t) return f.d === t.d ? dmy(f.d) : dmy(f.d) + " – " + dmy(t.d);
            if (f) return "Từ " + dmy(f.d);
            if (t) return "Đến " + dmy(t.d);
            return "";
        }
        const yr = String(new Date().getFullYear());
        const sameYear = (!f || f.d.slice(0, 4) === yr) && (!t || t.d.slice(0, 4) === yr);
        const part = (x, dflt) => (sameYear ? dm(x.d) : dmy(x.d)) + " " + (x.t || dflt).slice(0, 5);
        if (f && t) return part(f, "00:00:00") + " – " + part(t, "23:59:59");
        if (f) return "Từ " + part(f, "00:00:00");
        if (t) return "Đến " + part(t, "23:59:59");
        return "";
    }

    const WEEK = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
    const PRESETS = [["today", "Hôm nay"], ["yesterday", "Hôm qua"], ["d7", "7 ngày qua"], ["d30", "30 ngày qua"],
        ["month", "Tháng này"], ["lastmonth", "Tháng trước"]];

    function openDateRange(anchor, o) {
        o = o || {};
        const mode = o.mode === "date" || o.mode === "datetimerange" ? o.mode : "daterange";
        const isDate = mode === "date", isDT = mode === "datetimerange";
        const S = { fromD: "", toD: "", ft: [0, 0, 0], tt: [23, 59, 59] };
        const f = o.from ? norm(o.from) : null, t = o.to ? norm(o.to) : null;
        if (f) { S.fromD = f.d; if (f.t) S.ft = f.t.split(":").map(Number); }
        if (t) { S.toD = t.d; if (t.t) S.tt = t.t.split(":").map(Number); }
        const today = isoOf(new Date());
        const viewOf = (iso) => ({ y: +iso.slice(0, 4), m: +iso.slice(5, 7) });
        const V = { L: viewOf(S.fromD || today), R: viewOf(S.toD || S.fromD || today) };
        const min = o.min ? norm(o.min) : null, max = o.max ? norm(o.max) : null;
        const hms = (a) => a.map((x) => pad(x)).join(":");

        const root = document.createElement("div");
        root.className = "hub-dr hub-dr-" + mode;
        const calHtml = (side, title) => `<div class="hub-dr-cal" data-side="${side}">`
            + (title ? `<div class="hub-dr-caltitle">${title}</div>` : "")
            + `<div class="hub-dr-head"><button type="button" class="hub-dr-nav" data-nav="${side}:-1" aria-label="Tháng trước">‹</button>`
            + `<span class="hub-dr-month"></span><button type="button" class="hub-dr-nav" data-nav="${side}:1" aria-label="Tháng sau">›</button></div>`
            + `<div class="hub-dr-grid"></div>`
            + (isDT ? timeHtml(side) : "") + `</div>`;
        const spin = (side, u) => `<span class="hub-dr-spin"><button type="button" class="hub-dr-sbtn" data-spin="${side}:${u}:1" aria-label="Tăng">${ICON.up}</button>`
            + `<input type="text" class="hub-dr-tin" inputmode="numeric" maxlength="2" data-side="${side}" data-u="${u}" aria-label="${u === "h" ? "Giờ" : u === "m" ? "Phút" : "Giây"}">`
            + `<button type="button" class="hub-dr-sbtn" data-spin="${side}:${u}:-1" aria-label="Giảm">${ICON.down}</button></span>`;
        function timeHtml(side) {
            return `<div class="hub-dr-time" data-side="${side}">${spin(side, "h")}<b>:</b>${spin(side, "m")}<b>:</b>${spin(side, "s")}</div>`;
        }
        let html = "";
        if (!isDate && o.presets !== false) {
            html += '<div class="hub-dr-presets">' + PRESETS.map((p) => `<button type="button" class="hub-dr-preset" data-preset="${p[0]}">${p[1]}</button>`).join("") + "</div>";
        }
        html += '<div class="hub-dr-cals">' + calHtml("L", isDate ? "" : "Từ") + (isDate ? "" : calHtml("R", "Đến")) + "</div>";
        html += isDate
            ? '<div class="hub-dr-foot"><button type="button" class="btn btn-sm btn-outline-secondary" data-act="today">Hôm nay</button>'
              + '<button type="button" class="btn btn-sm btn-outline-secondary" data-act="clear">Xóa</button></div>'
            : '<div class="hub-dr-foot"><span class="hub-dr-summary"></span>'
              + '<button type="button" class="btn btn-sm btn-outline-secondary" data-act="clear">Xóa</button>'
              + '<button type="button" class="btn btn-sm btn-primary" data-act="ok">Đồng ý</button></div>';
        root.innerHTML = html;

        const outVals = () => {
            const mk = (d, tm) => (d ? (isDT ? d + "T" + hms(tm) : d) : "");
            let ft = S.ft, tt = S.tt;
            if (isDT && S.fromD && S.fromD === S.toD && hms(ft) > hms(tt)) { const x = ft; ft = tt; tt = x; }
            return [mk(S.fromD, ft), mk(S.toD, tt)];
        };
        function paintCal(side) {
            const v = V[side];
            const cal = root.querySelector(`.hub-dr-cal[data-side="${side}"]`);
            if (!cal) return;
            cal.querySelector(".hub-dr-month").textContent = "Tháng " + v.m + " " + v.y;
            const first = new Date(v.y, v.m - 1, 1);
            const start = new Date(v.y, v.m - 1, 1 - ((first.getDay() + 6) % 7));
            let h = WEEK.map((w) => `<span class="hub-dr-wd">${w}</span>`).join("");
            for (let i = 0; i < 42; i++) {
                const d = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i);
                const iso = isoOf(d);
                const cls = ["hub-dr-day"];
                const other = d.getMonth() !== v.m - 1;
                if (other) cls.push("is-other");
                if (iso === today && !other) cls.push("is-today");
                // days of the neighbouring months are never drawn as selected (they show in their own month)
                if (!other && iso === S.fromD) cls.push("is-start");
                if (!other && (isDate ? iso === S.fromD : iso === S.toD)) cls.push("is-end");
                if (!other && S.fromD && S.toD && iso > S.fromD && iso < S.toD) cls.push("is-in");
                const dis = (min && iso < min.d) || (max && iso > max.d) ? " disabled" : "";
                h += `<button type="button" class="${cls.join(" ")}" data-d="${iso}"${dis}>${d.getDate()}</button>`;
            }
            cal.querySelector(".hub-dr-grid").innerHTML = h;
        }
        function paintTimes() {
            root.querySelectorAll(".hub-dr-tin").forEach((inp) => {
                const arr = inp.dataset.side === "L" ? S.ft : S.tt;
                const i = { h: 0, m: 1, s: 2 }[inp.dataset.u];
                if (document.activeElement !== inp) inp.value = pad(arr[i]);
            });
        }
        function paintSummary() {
            const el = root.querySelector(".hub-dr-summary");
            if (!el) return;
            const v = outVals();
            el.textContent = formatRange(mode, v[0], v[1]) || "Chưa chọn";
        }
        const paintAll = () => { paintCal("L"); if (!isDate) paintCal("R"); paintTimes(); paintSummary(); Pop.position(); };
        const apply = (a, b) => { Pop.close(true); if (o.onApply) o.onApply(a, b); };
        const setTimeDefaults = () => { S.ft = [0, 0, 0]; S.tt = [23, 59, 59]; };

        function preset(name) {
            const now = new Date();
            const dt = (y, m, d) => isoOf(new Date(y, m, d));
            const y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
            let a = today, b = today;
            if (name === "yesterday") a = b = dt(y, m, d - 1);
            else if (name === "d7") a = dt(y, m, d - 6);
            else if (name === "d30") a = dt(y, m, d - 29);
            else if (name === "month") { a = dt(y, m, 1); b = dt(y, m + 1, 0); }
            else if (name === "lastmonth") { a = dt(y, m - 1, 1); b = dt(y, m, 0); }
            S.fromD = a; S.toD = b;
            setTimeDefaults();
            V.L = viewOf(a); V.R = viewOf(b);
        }

        root.addEventListener("click", (e) => {
            const tg = e.target.closest ? e.target : e.target.parentNode;
            let b = tg.closest("[data-nav]");
            if (b) {
                const [side, dir] = b.dataset.nav.split(":");
                const v = V[side];
                const n = new Date(v.y, v.m - 1 + Number(dir), 1);
                V[side] = { y: n.getFullYear(), m: n.getMonth() + 1 };
                paintCal(side); Pop.position();
                return;
            }
            b = tg.closest(".hub-dr-day");
            if (b && !b.disabled) {
                const d = b.dataset.d;
                if (isDate) { apply(d, ""); return; }
                const side = b.closest(".hub-dr-cal").dataset.side;
                if (side === "L") { S.fromD = d; if (S.toD && S.toD < d) S.toD = d; }
                else { S.toD = d; if (S.fromD && S.fromD > d) S.fromD = d; }
                paintAll();
                return;
            }
            b = tg.closest("[data-preset]");
            if (b) { preset(b.dataset.preset); paintAll(); return; }
            b = tg.closest("[data-spin]");
            if (b) {
                const [side, u, dir] = b.dataset.spin.split(":");
                const arr = side === "L" ? S.ft : S.tt, i = { h: 0, m: 1, s: 2 }[u], mod = u === "h" ? 24 : 60;
                arr[i] = (arr[i] + Number(dir) + mod) % mod;
                paintTimes(); paintSummary();
                return;
            }
            b = tg.closest("[data-act]");
            if (b) {
                const act = b.dataset.act;
                if (act === "today") apply(today, "");
                else if (act === "clear") { Pop.close(true); if (o.onClear) o.onClear(); }
                else if (act === "ok") { const v = outVals(); apply(v[0], v[1]); }
            }
        });
        root.addEventListener("input", (e) => {
            const inp = e.target;
            if (!inp.classList || !inp.classList.contains("hub-dr-tin")) return;
            inp.value = inp.value.replace(/\D/g, "").slice(0, 2);
            if (inp.value === "") return;
            const arr = inp.dataset.side === "L" ? S.ft : S.tt, u = inp.dataset.u;
            arr[{ h: 0, m: 1, s: 2 }[u]] = Math.min(Number(inp.value), u === "h" ? 23 : 59);
            paintSummary();
        });
        root.addEventListener("change", (e) => {
            if (e.target.classList && e.target.classList.contains("hub-dr-tin")) {
                if (e.target.value === "") {
                    const arr = e.target.dataset.side === "L" ? S.ft : S.tt;
                    e.target.value = pad(arr[{ h: 0, m: 1, s: 2 }[e.target.dataset.u]]);
                } else {
                    const u = e.target.dataset.u;
                    e.target.value = pad(Math.min(Number(e.target.value), u === "h" ? 23 : 59));
                }
            }
        });
        const handle = Pop.open(anchor, root, { className: "hub-pop-dr", owner: o._owner });
        if (!handle) return null;
        paintAll();
        return { close: () => Pop.close(true), el: root };
    }

    const HubDateRange = {
        open: openDateRange,
        format: formatRange,
        parse: parseDateText,
        _norm: norm,
    };

    // ------------------------------------------------------------------ pure grid logic
    const TEXT_OPS = [["contains", "Chứa"], ["notContains", "Không chứa"], ["equals", "Bằng"],
        ["startsWith", "Bắt đầu bằng"], ["endsWith", "Kết thúc bằng"]];
    const NUM_OPS = [["eq", "="], ["ne", "≠"], ["gt", ">"], ["gte", "≥"], ["lt", "<"], ["lte", "≤"]];
    const TYPES = ["text", "number", "select", "date", "daterange", "datetimerange"];
    const RANGE_TYPES = ["daterange", "datetimerange"];
    const opsOf = (type) => (type === "text" ? TEXT_OPS : type === "number" ? NUM_OPS : []);
    const opLabel = (type, op) => { const x = opsOf(type).find((p) => p[0] === op); return x ? x[1] : op; };

    function normOptions(list) {
        if (!Array.isArray(list)) return [];
        return list.map((x) => {
            if (Array.isArray(x)) return { value: String(x[0]), label: String(x.length > 1 ? x[1] : x[0]) };
            if (x && typeof x === "object") return { value: String(x.value), label: String(x.label != null ? x.label : x.value) };
            return { value: String(x), label: String(x) };
        });
    }
    function titleOf(th) {
        if (th.dataset && th.dataset.title) return th.dataset.title;
        const c = th.cloneNode(true);
        c.querySelectorAll(".hub-grid-sorticon").forEach((n) => n.remove());
        return (c.textContent || "").replace(/\s+/g, " ").trim();
    }
    /** Column definitions (plain objects, plus `th`) from the header row. */
    function parseColumns(row) {
        return Array.from(row.children).map((th, index) => {
            const d = th.dataset || {};
            const key = d.key || "";
            let type = (d.filter || "").trim();
            if (!key || TYPES.indexOf(type) < 0) type = "";
            const all = opsOf(type).map((p) => p[0]);
            let ops = d.ops ? d.ops.split(",").map((s) => s.trim()).filter((s) => all.indexOf(s) >= 0) : all;
            if (!ops.length) ops = all;
            const def = type === "text" ? "contains" : type === "number" ? "eq" : "";
            let options = [];
            if (d.options) { try { options = normOptions(JSON.parse(d.options)); } catch (e) { options = []; } }
            return {
                index, th, key, type, title: titleOf(th),
                param: d.param || key, pFrom: d.paramFrom || key + "_from", pTo: d.paramTo || key + "_to",
                pOp: d.paramOp || "", ops, defaultOp: def && ops.indexOf(def) < 0 ? ops[0] : def,
                options, allLabel: d.allLabel != null ? d.allLabel : "Tất cả", allValue: d.allValue != null ? d.allValue : "",
                placeholder: d.placeholder || "", sortable: !!key && th.hasAttribute("data-sort"),
                sortType: ["text", "num", "date"].indexOf(d.sort) >= 0 ? d.sort : "text",
                canHide: !!key && d.hide !== "no", hidden: th.hasAttribute("data-hidden"),
                rownum: th.hasAttribute("data-rownum"), value: d.value,
            };
        });
    }
    function isActive(col, f) {
        if (!col || !col.type || !f) return false;
        switch (col.type) {
            case "select": return f.value != null && String(f.value) !== "" && String(f.value) !== col.allValue;
            case "number": return parseNum(f.value) !== null;
            case "text": return String(f.value == null ? "" : f.value).trim() !== "";
            case "date": return !!f.value;
            default: return !!(f.value || f.value2);
        }
    }
    function inRange(cell, from, to) {
        const c = norm(cell);
        if (!c) return false;
        const f = from ? norm(from) : null;
        const t = to ? norm(to) : null;
        if (c.t == null) {
            if (f && c.d < f.d) return false;
            if (t && c.d > t.d) return false;
            return true;
        }
        const key = c.d + "T" + c.t;
        if (f && key < f.d + "T" + (f.t || "00:00:00")) return false;
        if (t) {
            let tt = t.t || "23:59:59";
            if (/T\d\d:\d\d$/.test(String(to).trim())) tt = tt.slice(0, 5) + ":59";
            if (key > t.d + "T" + tt) return false;
        }
        return true;
    }
    /** Does a cell value pass a filter? `filter` = {value, value2}. */
    function match(type, op, cellValue, filter) {
        const fv = filter ? filter.value : "", fv2 = filter ? filter.value2 : "";
        switch (type) {
            case "text": {
                const b = stripVN(String(fv == null ? "" : fv).trim());
                if (!b) return true;
                const a = stripVN(cellValue);
                switch (op || "contains") {
                    case "notContains": return !a.includes(b);
                    case "equals": return a.trim() === b;
                    case "startsWith": return a.startsWith(b);
                    case "endsWith": return a.endsWith(b);
                    default: return a.includes(b);
                }
            }
            case "number": {
                const f = parseNum(fv);
                if (f === null) return true;
                const n = parseNum(cellValue);
                if (n === null) return op === "ne";
                switch (op || "eq") {
                    case "ne": return n !== f;
                    case "gt": return n > f;
                    case "gte": return n >= f;
                    case "lt": return n < f;
                    case "lte": return n <= f;
                    default: return n === f;
                }
            }
            case "select":
                if (fv == null || String(fv) === "") return true;
                return String(cellValue == null ? "" : cellValue).trim() === String(fv).trim();
            case "date": {
                if (!fv) return true;
                const c = norm(cellValue);
                return !!c && c.d === String(fv).slice(0, 10);
            }
            case "daterange":
            case "datetimerange":
                if (!fv && !fv2) return true;
                return inRange(cellValue, fv, fv2);
            default: return true;
        }
    }
    function parseSortSpec(s) {
        s = String(s || "").trim();
        if (!s) return null;
        return s.charAt(0) === "-" ? { key: s.slice(1), dir: "desc" } : { key: s, dir: "asc" };
    }
    /** state -> URLSearchParams (grid params + opts.fixedParams). */
    function toParams(columns, state, opts) {
        opts = opts || {};
        const p = new URLSearchParams();
        const filters = (state && state.filters) || {};
        columns.forEach((col) => {
            if (!col.key || !col.type) return;
            const f = filters[col.key];
            if (!isActive(col, f)) return;
            if (col.type === "text") p.set(col.param, String(f.value).trim());
            else if (col.type === "number") p.set(col.param, String(parseNum(f.value)));
            else if (col.type === "select" || col.type === "date") p.set(col.param, String(f.value));
            else { if (f.value) p.set(col.pFrom, String(f.value)); if (f.value2) p.set(col.pTo, String(f.value2)); }
            if ((col.type === "text" || col.type === "number") && col.pOp && f.op && f.op !== col.defaultOp) p.set(col.pOp, f.op);
        });
        const s = state && state.sort, def = parseSortSpec(opts.defaultSort);
        if (s && s.key && !(def && def.key === s.key && def.dir === s.dir)) {
            p.set(opts.sortParam || "sort", (s.dir === "desc" ? "-" : "") + s.key);
        }
        const fx = opts.fixedParams || {};
        Object.keys(fx).forEach((k) => p.set(k, String(fx[k])));
        return p;
    }
    /** URL search (string or URLSearchParams) -> {filters (active only), sort}. Inverse of toParams. */
    function fromParams(columns, search, opts) {
        opts = opts || {};
        const sp = search instanceof URLSearchParams ? search : new URLSearchParams(String(search || ""));
        const filters = {};
        columns.forEach((col) => {
            if (!col.key || !col.type) return;
            let f = null;
            if (col.type === "text" || col.type === "number" || col.type === "select" || col.type === "date") {
                const v = sp.get(col.param);
                if (v != null && v !== "") f = { op: col.defaultOp, value: col.type === "number" ? asTyped(v) : v, value2: "" };
                if (f && (col.type === "text" || col.type === "number") && col.pOp) {
                    const op = sp.get(col.pOp);
                    if (op && col.ops.indexOf(op) >= 0) f.op = op;
                }
            } else {
                const a = sp.get(col.pFrom) || "", b = sp.get(col.pTo) || "";
                if (a || b) f = { op: "", value: a, value2: b };
            }
            if (f && isActive(col, f)) filters[col.key] = f;
        });
        let sort = null;
        const sv = parseSortSpec(sp.get(opts.sortParam || "sort"));
        if (sv && columns.some((c) => c.key === sv.key && c.sortable)) sort = sv;
        if (!sort) sort = parseSortSpec(opts.defaultSort);
        return { filters, sort };
    }

    /** Does a query string carry a non-empty grid state (an active filter, or an explicit sort)? */
    function stateNonEmpty(columns, sp, opts) {
        const st = fromParams(columns, sp, opts);
        const sv = sp.get((opts && opts.sortParam) || "sort");
        return Object.keys(st.filters).length > 0 || (sv != null && sv !== "");
    }

    // ------------------------------------------------------------------ Grid instance
    let GID = 0;
    const INSTANCES = new Set();

    function normOpts(root, o) {
        const d = root.dataset || {};
        o = o || {};
        const pick = (a, b, dflt) => (a !== undefined ? a : b !== undefined ? b : dflt);
        const mode = pick(o.mode, d.mode, "client") === "server" ? "server" : "client";
        let url;
        if (o.url !== undefined) url = !!o.url;
        else if (d.url !== undefined) url = !/^(false|0|no)$/i.test(d.url);
        else url = mode === "server";
        const fixed = {};
        Object.keys(o.fixedParams || {}).forEach((k) => { fixed[k] = String(o.fixedParams[k]); });
        return {
            mode, url, table: o.table || "", toolbar: o.toolbar,
            storeKey: pick(o.storeKey, d.storeKey, ""), sortParam: pick(o.sortParam, d.sortParam, "sort"),
            defaultSort: pick(o.defaultSort, d.defaultSort, ""),
            compactBelow: Number(pick(o.compactBelow, d.compactBelow, 768)) || 768,
            resetParams: o.resetParams || [], fixedParams: fixed, onChange: o.onChange,
            loading: o.loading !== undefined ? !!o.loading
                : (d.loading !== undefined ? !/^(false|0|no)$/i.test(d.loading) : mode === "server"),
            loadingTimeout: Number(pick(o.loadingTimeout, d.loadingTimeout, 15000)),
            urlMode: ["query", "hash", "reload"].indexOf(pick(o.urlMode, d.urlMode, "")) >= 0
                ? pick(o.urlMode, d.urlMode, "") : (mode === "server" ? "hash" : "query"),
            resetButton: o.resetButton !== undefined ? !!o.resetButton
                : (d.resetButton !== undefined ? !/^(false|0|no)$/i.test(d.resetButton) : true),
            clearButton: o.clearButton !== undefined ? !!o.clearButton
                : (d.clearButton !== undefined ? !/^(false|0|no)$/i.test(d.clearButton) : true),
            selectCombobox: o.selectCombobox !== undefined ? !!o.selectCombobox
                : (d.selectCombobox !== undefined ? !/^(false|0|no)$/i.test(d.selectCombobox) : true),
            historyPush: o.historyPush !== undefined ? !!o.historyPush
                : (d.historyPush !== undefined ? !/^(false|0|no)$/i.test(d.historyPush) : false),
        };
    }
    const mk = (tag, cls, html) => {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (html != null) e.innerHTML = html;
        return e;
    };

    class Grid {
        constructor(root, opts) {
            this.root = root;
            this.opts = normOpts(root, opts);
            this.mode = this.opts.mode;
            this.id = "g" + (++GID);
            this._f = {};
            this._sort = null;
            this._cols = [];
            this._ctl = {};
            this._hidden = new Set();
            this._seen = new Set();
            this._defaults = {};
            this._loading = false;
            this._loadTimer = 0;
            this._initFrom = "";
            this._hasStored = false;
            this._depth = 0;
            this._alive = true;
            this._bound = false;
            this._idx = 0;
            this._didSort = false;
            this._lastFocus = null;
            this._lastQS = "";
            this.table = null;
            this.headerRow = null;
            this.filterRow = null;
            this.shown = 0;
            this.total = 0;
            root.setAttribute("data-hub-grid-id", this.id);
            root.classList.add("hub-grid");
            root.__hubGrid = this;
            INSTANCES.add(this);
            this._style = mk("style");
            this._style.setAttribute("data-hub-grid-style", this.id);
            document.head.appendChild(this._style);
            this._ovfList = mk("div", "hub-grid-menu hub-grid-ovf");
            this._ovfList.addEventListener("click", (e) => {
                if (e.target.closest && e.target.closest("button, a")) setTimeout(() => Pop.close(true), 0);
            });

            this._bind();
            this._setupToolbar();
            this._initCompact();
            this._lastQS = this.params().toString();
            if (this._initFrom === "query") this._writeHash(this._hashParams(), true, true);   // move old query links into the hash
            if (this.opts.urlMode === "hash" && this.opts.historyPush && this.opts.url) {
                G.addEventListener("hashchange", this._onHash = () => { if (this._alive) this._applyFromHash(); });
            }
            if (this._initFrom) {
                // server-rendered first paint only knows the query string: ask the app for the filtered data once
                Promise.resolve().then(() => {
                    if (!this._alive) return;
                    if (this.opts.loading) this._setLoading(true);
                    this._emit(this.params(), true);
                });
            }

            root.addEventListener("click", this._onClick = (e) => this._headerClick(e));
            root.addEventListener("focusin", this._onFocusIn = (e) => this._rememberFocus(e.target));
            root.addEventListener("focusout", this._onFocusOut = (e) => { if (e.target.isConnected) this._lastFocus = null; });
            this._mo = new MutationObserver((records) => this._check(records));
            this._mo.observe(root, { childList: true, subtree: true });
            this._ro = null;
            const relayout = () => this._schedLayout();
            if (typeof ResizeObserver !== "undefined" && this.toolbar) {
                this._ro = new ResizeObserver(relayout);
                this._ro.observe(this.toolbar);
            } else {
                G.addEventListener("resize", this._onWinResize = relayout);
            }
            this._layoutActions();
        }

        // ---------------------------------------------------------------- guards
        _own(fn) {
            if (this._depth === 0 && this._mo) {
                const pre = this._mo.takeRecords();
                if (pre.length) { this._depth++; try { this._check(pre); } finally { this._depth--; } }
            }
            this._depth++;
            try { return fn(); } finally {
                this._depth--;
                if (this._depth === 0 && this._mo) this._mo.takeRecords();
            }
        }
        _tableNow() { return this.root.querySelector(this.opts.table || "table"); }
        _headNow(table) { return table ? table.querySelector("thead tr:not(.hub-grid-filter-row)") : null; }
        /** Detects replaced table / header / filter row and rebinds; re-applies client filter for new rows. */
        _check(records) {
            if (!this._alive) return;
            if (this._loading && records && records.some((r) => Array.from(r.addedNodes).some((n) => n.nodeType === 1
                && (/^(TR|TBODY|TABLE)$/.test(n.tagName) || (n.querySelector && n.querySelector("tr")))))) this._setLoading(false);
            const t = this._tableNow();
            const need = t !== this.table || (t && (this._headNow(t) !== this.headerRow
                || !this.filterRow || !this.filterRow.isConnected));
            if (need) this._rebindWithFocus();
            else if (this.mode === "client" && this.table) {
                clearTimeout(this._applyTimer);
                this._applyTimer = setTimeout(() => { if (this._alive) this._own(() => this._applyClient()); }, 30);
            }
            if (this.toolbar && !this.toolbar.isConnected) this._own(() => { this._setupToolbar(); this._layoutActions(); });
        }
        _rebindWithFocus() {
            const lf = this._lastFocus;
            this._bind();
            const a = document.activeElement;
            if (lf && (!a || a === document.body)) {
                const ctl = this._ctl[lf.key];
                if (ctl && ctl.el.isConnected) {
                    ctl.el.focus();
                    try { if (lf.start != null) ctl.el.setSelectionRange(lf.start, lf.end); } catch (e) { /* not a text input */ }
                }
            }
            this._lastFocus = null;
        }
        _rememberFocus(el) {
            const key = el && el.closest ? (this._keyOfEl(el)) : null;
            if (!key) return;
            let start = null, end = null;
            try { start = el.selectionStart; end = el.selectionEnd; } catch (e) { /* select */ }
            this._lastFocus = { key, start, end };
        }
        _keyOfEl(el) {
            for (const k of Object.keys(this._ctl)) if (this._ctl[k].el === el) return k;
            return null;
        }

        // ---------------------------------------------------------------- bind
        _col(key) { return this._cols.find((c) => c.key === key) || null; }
        _bind() {
            this._own(() => {
                const o = this.opts;
                const table = this._tableNow();
                const headerRow = this._headNow(table);
                if (!table || !headerRow) {
                    this.table = table; this.headerRow = null; this.filterRow = null; this._cols = [];
                    return;
                }
                const first = !this._bound;
                table.classList.add("hub-grid-table");
                const cols = parseColumns(headerRow);
                let initial = { filters: {}, sort: null };
                if (first) {
                    initial = { filters: {}, sort: parseSortSpec(o.defaultSort) };
                    if (this.mode === "server" && o.url) {
                        const qsp = new URLSearchParams(G.location.search);
                        if (o.urlMode === "hash") {
                            // hash first; a hash without grid params counts as empty -> fall back to the query string
                            const hsp = new URLSearchParams(String(G.location.hash || "").replace(/^#/, ""));
                            if (stateNonEmpty(cols, hsp, o)) { initial = fromParams(cols, hsp, o); this._initFrom = "hash"; }
                            else if (stateNonEmpty(cols, qsp, o)) { initial = fromParams(cols, qsp, o); this._initFrom = "query"; }
                        } else initial = fromParams(cols, qsp, o);
                    }
                    let stored = null;
                    if (o.storeKey) {
                        try { stored = JSON.parse(G.localStorage.getItem("hub.grid." + o.storeKey + ".hidden")); } catch (e) { stored = null; }
                    }
                    this._hasStored = Array.isArray(stored);
                    if (Array.isArray(stored)) stored.forEach((k) => this._hidden.add(k));
                    else cols.forEach((c) => { if (c.hidden && c.key) this._hidden.add(c.key); });
                    this._sort = initial.sort;
                }
                // data-hidden also applies to columns that first appear on a later rebind (no stored choice)
                cols.forEach((c) => {
                    if (!c.key) return;
                    if (!first && !this._seen.has(c.key) && c.hidden && !this._hasStored) this._hidden.add(c.key);
                    this._seen.add(c.key);
                });
                // state per column
                const nf = {};
                cols.forEach((col) => {
                    if (!col.type) return;
                    const prev = this._ctl[col.key];
                    if (!first && prev && prev.type === col.type && this._f[col.key]) { nf[col.key] = this._f[col.key]; return; }
                    let f = { op: col.defaultOp, value: "", value2: "" };
                    if (initial.filters[col.key]) f = Object.assign(f, initial.filters[col.key]);
                    else if (first && col.value != null) {
                        if (RANGE_TYPES.indexOf(col.type) >= 0) {
                            const parts = String(col.value).split("|");
                            f.value = parts[0] || ""; f.value2 = parts[1] || "";
                        } else f.value = col.type === "number" ? asTyped(String(col.value)) : String(col.value);
                    }
                    nf[col.key] = f;
                });
                cols.forEach((c) => {   // defaults for "reset": th data-value seen the FIRST time a key appears
                    if (!c.type || this._defaults[c.key]) return;
                    const d = { op: c.defaultOp, value: "", value2: "" };
                    if (c.value != null) {
                        if (RANGE_TYPES.indexOf(c.type) >= 0) { const p = String(c.value).split("|"); d.value = p[0] || ""; d.value2 = p[1] || ""; }
                        else d.value = c.type === "number" ? asTyped(String(c.value)) : String(c.value);
                    }
                    this._defaults[c.key] = d;
                });
                this._f = nf;
                if (this._sort && !cols.some((c) => c.key === this._sort.key && c.sortable)) this._sort = parseSortSpec(o.defaultSort);
                this._cols = cols;
                this.table = table;
                this.headerRow = headerRow;

                // controls (created once per key, reused)
                Object.keys(this._ctl).forEach((k) => {
                    const c = cols.find((x) => x.key === k);
                    if (!c || c.type !== this._ctl[k].type) {
                        const w = this._ctl[k].wrap;
                        if (w.parentNode) w.parentNode.removeChild(w);
                        delete this._ctl[k];
                    }
                });
                cols.forEach((col) => {
                    if (!col.type) return;
                    let ctl = this._ctl[col.key];
                    if (!ctl) ctl = this._ctl[col.key] = this._makeCtl(col);
                    ctl.col = col;
                    ctl.ops = this.mode === "server" && !col.pOp ? [] : col.ops.slice();
                    if (ctl.btn && ctl.clr) {
                        // the (x) already clears: a funnel holding only "Xóa lọc" is redundant
                        ctl.btn.hidden = !ctl.ops.length;
                        ctl.wrap.classList.toggle("has-fbtn", !!ctl.ops.length);
                    }
                    if (col.type === "select") this._fillSelect(ctl, col.options);
                    if (col.placeholder) ctl.el.setAttribute("placeholder", col.placeholder);
                });

                // filter row
                Array.from(headerRow.parentNode.children).forEach((r) => {
                    if (r.classList && r.classList.contains("hub-grid-filter-row")) r.parentNode.removeChild(r);
                });
                const fr = mk("tr", "hub-grid-filter-row");
                cols.forEach((col) => { const th = mk("th", "hub-grid-fth"); fr.appendChild(th); col._fth = th; });
                headerRow.parentNode.insertBefore(fr, headerRow.nextSibling);
                this.filterRow = fr;

                // sort icons
                cols.forEach((col) => {
                    if (!col.sortable) return;
                    col.th.classList.add("hub-grid-sortable");
                    if (!col.th.querySelector(".hub-grid-sorticon")) col.th.appendChild(mk("span", "hub-grid-sorticon", ICON.sortNone));
                });

                this._placeControls();
                this._bound = true;
                this._applyHidden();
                this._refreshUI();
                if (this.mode === "client") this._applyClient();
                this._setLoading(false);   // the app delivered a new table
            });
        }

        _makeCtl(col) {
            const key = col.key, type = col.type;
            const wrap = mk("div", "hub-grid-f hub-grid-f-" + type);
            let el;
            if (type === "select") el = mk("select", "form-select form-select-sm");
            else {
                el = mk("input", "form-control form-control-sm");
                el.type = "text";
                el.autocomplete = "off";
                if (type === "number") el.setAttribute("inputmode", "decimal");
                if (type === "date" || RANGE_TYPES.indexOf(type) >= 0) { el.readOnly = true; el.classList.add("hub-grid-date"); }
            }
            el.id = "hub-grid-" + this.id + "-" + key;
            el.setAttribute("aria-label", col.title || key);
            // Funnel menu (ops + "Xóa lọc") only where it has content: text and number filters.
            // select / dates clear through their own control; an active filter is marked on the wrapper.
            let btn = null;
            wrap.appendChild(el);
            if (type === "text" || type === "number") {
                btn = mk("button", "hub-grid-fbtn", ICON.funnel);
                btn.type = "button";
                btn.title = "Tùy chọn lọc";
                btn.setAttribute("aria-label", "Tùy chọn lọc");
                wrap.appendChild(btn);
            }
            // (x) inside a text/number filter, at the right edge: shown while the box has text,
            // click = clear this column. With it the funnel is shown only when it offers operators.
            let clr = null;
            if ((type === "text" || type === "number") && this.opts.clearButton) {
                clr = mk("button", "hub-grid-fclear", ICON.x);
                clr.type = "button";
                clr.tabIndex = -1;
                clr.title = "Xóa lọc";
                clr.setAttribute("aria-label", "Xóa lọc");
                clr.hidden = true;
                wrap.classList.add("has-fclear");
                wrap.appendChild(clr);   // after the funnel: input.nextSibling stays the funnel (1.1 contract)
            }
            const ctl = { key, type, wrap, el, btn, clr, col, ops: [], t: 0, inputId: el.id };
            const syncClr = () => { if (clr) clr.hidden = el.value === ""; };
            ctl.syncClr = syncClr;
            if (clr) clr.addEventListener("click", () => {
                clearTimeout(ctl.t); ctl.t = 0;
                el.value = "";
                syncClr();
                this.clear(key);
                el.focus();
            });
            // select filter -> combobox (type-ahead + arrow/x), unless selectCombobox:false or
            // search-combobox.js is not loaded (then it stays a plain <select>). The hidden <select>
            // keeps the value, so everything below (change, .value, _fillSelect) works unchanged.
            if (type === "select" && this.opts.selectCombobox && window.SearchCombobox) {
                const cb = window.SearchCombobox.enhance(el);
                cb.input.setAttribute("aria-label", col.title || key);
                ctl.inputId = cb.input.id;
            }

            if (btn) btn.addEventListener("click", () => this._openFunnel(key, btn));
            if (type === "select") {
                el.addEventListener("change", () => { this._f[key].value = el.value; this._commit(); });
            } else if (type === "text" || type === "number") {
                el.addEventListener("input", () => {
                    syncClr();
                    clearTimeout(ctl.t);
                    ctl.t = setTimeout(() => { ctl.t = 0; this._fromUI(key); }, 400);
                    this._rememberFocus(el);
                });
                el.addEventListener("keydown", (e) => {
                    if (e.key === "Enter") { clearTimeout(ctl.t); ctl.t = 0; this._fromUI(key); e.preventDefault(); }
                    else if (e.key === "Escape" && !Pop.cur) { clearTimeout(ctl.t); ctl.t = 0; el.value = ""; syncClr(); this._fromUI(key); }
                });
            } else {
                const open = () => this._openDate(key);
                el.addEventListener("click", open);
                el.addEventListener("keydown", (e) => {
                    if (e.key === "Enter" || e.key === "ArrowDown" || e.key === " ") { e.preventDefault(); open(); }
                    else if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); this.clear(key); }
                });
            }
            return ctl;
        }
        _fromUI(key) {
            const ctl = this._ctl[key], f = this._f[key];
            if (!ctl || !f) return;
            f.value = ctl.el.value;
            f.value2 = "";
            this._commit();
        }
        _fillSelect(ctl, options) {
            const col = ctl.col, f = this._f[ctl.key];
            const cur = f && f.value != null ? String(f.value) : "";
            const list = [{ value: col.allValue, label: col.allLabel }].concat(options);
            if (cur !== "" && !list.some((x) => x.value === cur)) list.push({ value: cur, label: cur });
            const sel = ctl.el;
            sel.innerHTML = list.map((x) => `<option value="${esc(x.value)}">${esc(x.label)}</option>`).join("");
            sel.value = cur !== "" ? cur : col.allValue;
        }
        _isDefaultState() {
            const sig = (c, f) => (isActive(c, f) ? JSON.stringify([f.op || "", String(f.value), String(f.value2 || "")]) : "");
            const same = this._cols.every((c) => !c.type || !this._f[c.key]
                || sig(c, this._f[c.key]) === sig(c, this._defaults[c.key] || { value: "" }));
            const ds = parseSortSpec(this.opts.defaultSort), cs = this._sort;
            return same && ((!ds && !cs) || !!(ds && cs && ds.key === cs.key && ds.dir === cs.dir));
        }
        _placeReset() {
            if (!this.opts.resetButton) return;
            if (!this._resetBtn) {
                const b = mk("button", "hub-grid-reset", ICON.funnelX);
                b.type = "button";
                b.title = "Xóa tất cả bộ lọc";
                b.setAttribute("aria-label", "Xóa tất cả bộ lọc");
                b.addEventListener("click", () => this.reset());
                this._resetBtn = b;
            }
            const b = this._resetBtn;
            if (this._compact) { if (b.parentNode && b.parentNode.classList.contains("hub-grid-tools")) b.parentNode.removeChild(b); return; }
            const host = this._cols.find((c) => c.rownum && c._fth) || this._cols.find((c) => !c.type && c._fth);
            if (host) { if (b.parentNode !== host._fth) host._fth.appendChild(b); }
            else if (this._tools && b.parentNode !== this._tools) this._tools.insertBefore(b, this._tools.firstChild);
        }
        _placeControls() {
            if (!this.table) return;
            this._placeReset();
            if (this._compact) {
                const panel = this._ensurePanel();
                panel.textContent = "";
                if (this.opts.resetButton) {
                    this._panelReset = mk("button", "hub-grid-reset hub-grid-panel-reset", ICON.funnelX);
                    this._panelReset.type = "button";
                    this._panelReset.addEventListener("click", () => this.reset());
                    panel.appendChild(this._panelReset);
                }
                this._cols.forEach((col) => {
                    const ctl = this._ctl[col.key];
                    if (!col.type || !ctl) return;
                    const field = mk("div", "hub-grid-pf");
                    const label = mk("label", "hub-grid-pl");
                    label.textContent = col.title || col.key;
                    label.htmlFor = ctl.inputId;
                    field.appendChild(label); field.appendChild(ctl.wrap);
                    field.dataset.hubKey = col.key;
                    field.hidden = this._hidden.has(col.key);
                    panel.appendChild(field);
                });
            } else {
                this._cols.forEach((col) => {
                    const ctl = col.type && this._ctl[col.key];
                    if (ctl && col._fth) col._fth.appendChild(ctl.wrap);
                });
            }
        }

        // ---------------------------------------------------------------- UI refresh
        _syncCtl(ctl) {
            const f = this._f[ctl.key];
            if (!f) return;
            const col = ctl.col;
            if (ctl.type === "select") {
                if (ctl.el.value !== (f.value || col.allValue) && f.value !== "") {
                    if (!Array.from(ctl.el.options).some((o) => o.value === String(f.value))) this._fillSelect(ctl, col.options);
                }
                ctl.el.value = f.value !== "" && f.value != null ? String(f.value) : col.allValue;
            } else if (ctl.type === "text" || ctl.type === "number") {
                if (!ctl.t && ctl.el.value !== f.value) ctl.el.value = f.value;   // pending typing wins
                if (ctl.syncClr) ctl.syncClr();
            } else {
                const mode = ctl.type;
                const txt = formatRange(mode, f.value, f.value2);
                ctl.el.value = txt;
                ctl.el.title = txt;
            }
        }
        _activeCount() {
            return this._cols.filter((c) => c.type && isActive(c, this._f[c.key])).length;
        }
        _refreshUI() {
            this._cols.forEach((col) => {
                const ctl = col.type && this._ctl[col.key];
                if (!ctl) return;
                this._syncCtl(ctl);
                const f = this._f[col.key];
                if (ctl.btn) ctl.btn.classList.toggle("is-active", isActive(col, f));
                ctl.wrap.classList.toggle("is-active", isActive(col, f));
                if (ctl.btn) ctl.btn.title = "Tùy chọn lọc: " + opLabel(col.type, f.op);
            });
            this._cols.forEach((col) => {
                if (!col.sortable) return;
                const s = this._sort && this._sort.key === col.key ? this._sort.dir : "";
                col.th.classList.toggle("is-asc", s === "asc");
                col.th.classList.toggle("is-desc", s === "desc");
                col.th.setAttribute("aria-sort", s === "asc" ? "ascending" : s === "desc" ? "descending" : "none");
                const ic = col.th.querySelector(".hub-grid-sorticon");
                if (ic) ic.innerHTML = s === "asc" ? ICON.sortAsc : s === "desc" ? ICON.sortDesc : ICON.sortNone;
            });
            if (this.opts.resetButton) {
                const dflt = this._isDefaultState();
                [this._resetBtn, this._panelReset].forEach((b) => {
                    if (!b) return;
                    b.disabled = dflt;
                    b.classList.toggle("is-active", !dflt);
                    b.title = dflt ? "Chưa có bộ lọc nào" : "Xóa tất cả bộ lọc";
                    b.setAttribute("aria-label", b.title);
                });
            }
            if (this._toggle) {
                const n = this._activeCount();
                const b = this._toggle.querySelector(".hub-grid-badge");
                b.textContent = String(n);
                b.hidden = n === 0;
            }
        }

        // ---------------------------------------------------------------- hidden columns / tfoot
        _isHidden(col) { return !!col.key && this._hidden.has(col.key); }
        _visibleCount() { return this._cols.filter((c) => !this._isHidden(c)).length || 1; }
        _applyHidden() {
            const id = this.id;
            const idx = this._cols.filter((c) => this._isHidden(c)).map((c) => c.index + 1);
            const base = `[data-hub-grid-id="${id}"] .hub-grid-table > `;
            this._style.textContent = idx.map((i) => base + `thead > tr > :nth-child(${i}), ` + base
                + `tbody > tr:not(.hub-grid-norows):not(.hub-empty-row):not([data-hub-grid-skip]) > :nth-child(${i}) `
                + "{ display: none !important; }").join("\n");
            if (this.table) {
                Array.from(this.table.children).forEach((sec) => {
                    if (sec.tagName !== "TFOOT") return;
                    Array.from(sec.children).forEach((tr) => {
                        let at = 0;
                        Array.from(tr.children).forEach((cell) => {
                            if (!cell.hasAttribute("data-hub-colspan")) cell.setAttribute("data-hub-colspan", String(cell.colSpan || 1));
                            const orig = Number(cell.getAttribute("data-hub-colspan")) || 1;
                            let vis = 0;
                            for (let i = at; i < at + orig; i++) if (this._cols[i] && !this._isHidden(this._cols[i])) vis++;
                            if (!this._cols[at]) vis = orig;
                            cell.hidden = vis === 0;
                            if (vis > 0) cell.colSpan = vis;
                            at += orig;
                        });
                    });
                });
            }
            // by key, not by position: the panel also holds the reset button
            if (this._panel) Array.from(this._panel.children).forEach((fld) => {
                if (fld.dataset.hubKey) fld.hidden = this._hidden.has(fld.dataset.hubKey);
            });
        }
        _persistHidden() {
            if (!this.opts.storeKey) return;
            try { G.localStorage.setItem("hub.grid." + this.opts.storeKey + ".hidden", JSON.stringify(Array.from(this._hidden))); } catch (e) { /* storage off */ }
        }

        // ---------------------------------------------------------------- client apply
        _dataRows() {
            const groups = [];
            if (!this.table) return groups;
            Array.from(this.table.tBodies).forEach((tb) => {
                const rows = Array.from(tb.children).filter((r) => r.tagName === "TR"
                    && !r.classList.contains("hub-empty-row") && !r.classList.contains("hub-grid-norows")
                    && !r.hasAttribute("data-hub-grid-skip"));
                rows.forEach((r) => { if (r.__hubIdx === undefined) r.__hubIdx = this._idx++; });
                groups.push({ tb, rows });
            });
            return groups;
        }
        _cell(row, col) {
            const td = row.children[col.index];
            if (!td) return "";
            return td.dataset && td.dataset.value != null ? td.dataset.value : (td.textContent || "").trim();
        }
        /** Cell of a numeric column as a number: data-value is a machine value, text is Vietnamese. */
        _numCell(row, col) {
            const td = row.children[col.index];
            if (!td) return null;
            return td.dataset && td.dataset.value != null ? machineNum(td.dataset.value) : parseNum((td.textContent || "").trim());
        }
        _sortRows(groups) {
            const s = this._sort;
            const col = s ? this._cols.find((c) => c.key === s.key && c.sortable) : null;
            if (!col && !this._didSort) return;
            this._didSort = !!col;
            const keyOf = (row) => {
                if (!col) return null;
                if (col.sortType === "num") return this._numCell(row, col);
                const v = this._cell(row, col);
                if (col.sortType === "date") { const c = norm(v); return c ? c.d + "T" + (c.t || "00:00:00") : null; }
                return stripVN(v);
            };
            groups.forEach((g) => {
                const keys = new Map();
                g.rows.forEach((r) => keys.set(r, col ? keyOf(r) : null));
                const mult = s && s.dir === "desc" ? -1 : 1;
                const sorted = g.rows.slice().sort((a, b) => {
                    if (col) {
                        const ka = keys.get(a), kb = keys.get(b);
                        if (ka !== kb) {
                            if (ka === null) return 1;
                            if (kb === null) return -1;
                            return (ka < kb ? -1 : 1) * mult;
                        }
                    }
                    return a.__hubIdx - b.__hubIdx;
                });
                let k = 0;
                const set = new Set(g.rows);
                Array.from(g.tb.children).map((ch) => (set.has(ch) ? sorted[k++] : ch)).forEach((ch) => g.tb.appendChild(ch));
                g.rows = sorted;
            });
        }
        _applyClient() {
            if (!this.table) return;
            const groups = this._dataRows();
            this._sortRows(groups);
            const active = this._cols.filter((c) => c.type && isActive(c, this._f[c.key]));
            const rn = this._cols.find((c) => c.rownum);
            let shown = 0, total = 0;
            groups.forEach((g) => g.rows.forEach((row) => {
                total++;
                const ok = active.every((c) => { const f = this._f[c.key]; return match(c.type, f.op, c.type === "number" ? this._numCell(row, c) : this._cell(row, c), f); });
                row.hidden = !ok;
                if (ok) {
                    shown++;
                    if (rn && row.children[rn.index]) row.children[rn.index].textContent = String(shown);
                }
            }));
            Array.from(this.table.querySelectorAll(".hub-grid-norows")).forEach((r) => r.parentNode.removeChild(r));
            if (total > 0 && shown === 0 && groups.length) {
                const tr = mk("tr", "hub-grid-norows");
                const td = mk("td");
                td.colSpan = this._visibleCount();
                td.textContent = "Không có dòng nào khớp bộ lọc.";
                tr.appendChild(td);
                groups[0].tb.appendChild(tr);
            }
            this.shown = shown; this.total = total;
        }

        // ---------------------------------------------------------------- state / commit
        get state() {
            const filters = {};
            this._cols.forEach((c) => {
                const f = this._f[c.key];
                if (c.type && isActive(c, f)) filters[c.key] = { op: f.op || "", value: c.type === "number" ? asState(f.value) : f.value, value2: f.value2 || "" };
            });
            return { filters, sort: this._sort ? { key: this._sort.key, dir: this._sort.dir } : null };
        }
        params() {
            return toParams(this._cols, this.state, this.opts);
        }
        _commit(silent, noUrl) {
            this._own(() => {
                this._refreshUI();
                if (this.mode === "client") this._applyClient();
            });
            if (silent) return;
            const params = this.params();
            const qs = params.toString();
            if (qs === this._lastQS) return;
            this._lastQS = qs;
            const o = this.opts;
            if (o.url && !noUrl && o.urlMode !== "reload") {
                if (o.urlMode === "hash") this._writeHash(this._hashParams(), false, false);
                else this._pushUrl(params);
            }
            if (this.mode === "server" && o.loading) this._setLoading(true);
            this._emit(params, false);
            if (o.url && !noUrl && o.urlMode === "reload" && this.mode === "server") {
                const u = this._queryUrl(params);
                HubGrid._navigate(u);
            }
        }
        _emit(params, initial) {
            const detail = { state: this.state, params, grid: this, shown: this.shown, total: this.total, initial: !!initial };
            if (typeof this.opts.onChange === "function") this.opts.onChange(detail.state, params, this, { initial: !!initial });
            this.root.dispatchEvent(new G.CustomEvent("hubgrid:change", { detail, bubbles: true }));
        }
        _managedNames() {
            const names = new Set([this.opts.sortParam]);
            this._cols.forEach((c) => { if (c.type) [c.param, c.pFrom, c.pTo, c.pOp].forEach((n) => { if (n) names.add(n); }); });
            return names;
        }
        /** Current URL with the grid-managed query params replaced by `params` (other params and hash kept). */
        _queryUrl(params) {
            const u = new URL(G.location.href);
            const names = this._managedNames();
            this.opts.resetParams.forEach((n) => names.add(n));
            names.forEach((n) => u.searchParams.delete(n));
            params.forEach((v, k) => u.searchParams.set(k, v));
            return u;
        }
        _pushUrl(params) {
            const u = this._queryUrl(params);
            G.history.replaceState(G.history.state, "", u.pathname + u.search + u.hash);
        }
        /** Grid params only (no fixedParams): what goes into the hash. */
        _hashParams() {
            return toParams(this._cols, this.state, { sortParam: this.opts.sortParam, defaultSort: this.opts.defaultSort });
        }
        _writeHash(p, dropQuery, forceReplace) {
            const u = new URL(G.location.href);
            if (dropQuery) this._managedNames().forEach((n) => u.searchParams.delete(n));
            const h = p.toString();
            const target = u.pathname + u.search + (h ? "#" + h : "");
            if (target === G.location.pathname + G.location.search + G.location.hash) return;
            if (this.opts.historyPush && !forceReplace) G.history.pushState(G.history.state, "", target);
            else G.history.replaceState(G.history.state, "", target);
        }
        _setStateFrom(st) {
            this._cols.forEach((c) => {
                const f = this._f[c.key];
                if (!c.type || !f) return;
                const n = st.filters[c.key];
                f.op = (n && n.op) || c.defaultOp;
                f.value = n ? n.value : "";
                f.value2 = n ? (n.value2 || "") : "";
            });
            this._sort = st.sort;
        }
        _applyFromHash() {
            this._check();
            const sp = new URLSearchParams(String(G.location.hash || "").replace(/^#/, ""));
            this._setStateFrom(fromParams(this._cols, sp, this.opts));
            this._commit(false, true);
        }
        // ---------------------------------------------------------------- loading state (server mode, opt-in)
        loading(on) {
            if (on === undefined) return this._loading;
            this._setLoading(!!on);
            return this;
        }
        _setLoading(on) {
            clearTimeout(this._loadTimer);
            this._loadTimer = 0;
            if (this.mode !== "server") on = false;
            if (on === this._loading && !on) return;
            this._loading = on;
            this.root.classList.toggle("is-loading", on);
            if (on) {
                this.root.setAttribute("aria-busy", "true");
                const t = this.opts.loadingTimeout;
                if (t > 0) this._loadTimer = setTimeout(() => { this._loadTimer = 0; this._setLoading(false); }, t);
            } else this.root.removeAttribute("aria-busy");
        }
        _cycleSort(col) {
            const cur = this._sort;
            let next;
            if (cur && cur.key === col.key) next = cur.dir === "asc" ? { key: col.key, dir: "desc" } : null;
            else next = { key: col.key, dir: "asc" };
            if (!next && this.opts.defaultSort) {
                next = parseSortSpec(this.opts.defaultSort);
                if (cur && next && next.key === cur.key && next.dir === cur.dir) next = { key: col.key, dir: "asc" };
            }
            this._sort = next;
            this._commit();
        }
        _headerClick(e) {
            const th = e.target.closest ? e.target.closest("th.hub-grid-sortable") : null;
            if (!th || !this.headerRow || th.parentNode !== this.headerRow) return;
            if (e.target.closest("a, button, input, select, label, textarea")) return;
            const col = this._cols.find((c) => c.th === th);
            if (col) this._cycleSort(col);
        }

        // ---------------------------------------------------------------- popovers: funnel, dates, chooser
        _openFunnel(key, anchor) {
            const col = this._col(key), ctl = this._ctl[key], f = this._f[key];
            if (!col || !ctl) return;
            const box = mk("div", "hub-grid-menu");
            if (ctl.ops.length) {
                ctl.ops.forEach((op) => {
                    const b = mk("button", "hub-grid-menu-item",
                        `<span class="hub-grid-check">${f.op === op ? ICON.check : ""}</span><span>${esc(opLabel(col.type, op))}</span>`);
                    b.type = "button";
                    b.setAttribute("role", "menuitemradio");
                    b.setAttribute("aria-checked", f.op === op ? "true" : "false");
                    b.addEventListener("click", () => {
                        f.op = op;
                        Pop.close(true);
                        if (isActive(col, f)) this._commit(); else this._refreshUI();
                    });
                    box.appendChild(b);
                });
                box.appendChild(mk("div", "hub-grid-divider"));
            }
            const clr = mk("button", "hub-grid-menu-item", '<span class="hub-grid-check"></span><span>Xóa lọc</span>');
            clr.type = "button";
            clr.addEventListener("click", () => { Pop.close(true); this.clear(key); });
            box.appendChild(clr);
            Pop.open(anchor, box, { owner: this, className: "hub-grid-menu-pop" });
        }
        _openDate(key) {
            const ctl = this._ctl[key], f = this._f[key];
            if (!ctl || !f) return;
            const mode = ctl.type;
            openDateRange(ctl.el, {
                mode, from: f.value, to: f.value2, _owner: this,
                onApply: (a, b) => { f.value = a || ""; f.value2 = mode === "date" ? "" : (b || ""); this._commit(); },
                onClear: () => this.clear(key),
            });
        }
        _openChooser(anchor) {
            const box = mk("div", "hub-grid-menu hub-grid-chooser");
            const cols = this._cols.filter((c) => c.key && c.title);
            const boxes = [];
            cols.forEach((c) => {
                const lab = mk("label", "hub-grid-menu-item hub-grid-checkrow");
                const cb = mk("input");
                cb.type = "checkbox";
                cb.checked = !this._isHidden(c);
                cb.disabled = !c.canHide;
                cb.addEventListener("change", () => {
                    if (cb.checked) this._hidden.delete(c.key); else this._hidden.add(c.key);
                    this._persistHidden();
                    this.apply();
                });
                const span = mk("span");
                span.textContent = c.title;
                lab.appendChild(cb); lab.appendChild(span);
                box.appendChild(lab);
                boxes.push([cb, c]);
            });
            box.appendChild(mk("div", "hub-grid-divider"));
            const all = mk("button", "hub-grid-menu-item");
            all.type = "button";
            all.textContent = "Hiện tất cả";
            all.addEventListener("click", () => {
                this._hidden.clear();
                boxes.forEach((p) => { p[0].checked = true; });
                this._persistHidden();
                this.apply();
            });
            box.appendChild(all);
            Pop.open(anchor, box, { owner: this, className: "hub-grid-menu-pop" });
        }

        // ---------------------------------------------------------------- toolbar, overflow, compact
        _setupToolbar() {
            this._own(() => {
                const o = this.opts;
                let tb = o.toolbar;
                if (typeof tb === "string") tb = document.querySelector(tb);
                if (!tb) tb = this.root.querySelector("[data-hub-grid-toolbar]");
                if (!tb) {
                    tb = mk("div", "hub-grid-toolbar");
                    this.root.insertBefore(tb, this.root.firstChild);
                }
                tb.classList.add("hub-grid-toolbar");
                this.toolbar = tb;
                this._actions = tb.querySelector("[data-hub-grid-actions]");
                if (this._actions) {
                    this._actions.classList.add("hub-grid-actions");
                    this._actItems = this._actItems && this._actItems.length ? this._actItems : Array.from(this._actions.children);
                }
                if (this._tools && this._tools.parentNode) this._tools.parentNode.removeChild(this._tools);
                this._tools = mk("span", "hub-grid-tools");
                this._gear = mk("button", "btn btn-sm btn-outline-secondary hub-grid-gear", ICON.gear);
                this._gear.type = "button";
                this._gear.title = "Cột hiển thị";
                this._gear.setAttribute("aria-label", "Cột hiển thị");
                this._gear.addEventListener("click", () => this._openChooser(this._gear));
                this._tools.appendChild(this._gear);
                tb.appendChild(this._tools);
                this._toggle = null;
                this._placeReset();
                if (this._compact) this._addToggle();
            });
        }
        _addToggle() {
            if (this._toggle || !this._tools) return;
            const b = mk("button", "btn btn-sm btn-outline-secondary hub-grid-filter-toggle",
                ICON.funnel + ' <span>Lọc</span> <span class="badge hub-grid-badge" hidden>0</span>');
            b.type = "button";
            b.setAttribute("aria-expanded", "false");
            b.addEventListener("click", () => {
                const p = this._ensurePanel();
                p.hidden = !p.hidden;
                b.setAttribute("aria-expanded", p.hidden ? "false" : "true");
            });
            this._tools.insertBefore(b, this._gear);
            this._toggle = b;
        }
        _ensurePanel() {
            if (!this._panel) { this._panel = mk("div", "hub-grid-panel"); this._panel.hidden = true; }
            const p = this._panel, tb = this.toolbar;
            if (tb && tb !== this.root && this.root.contains(tb)) {
                if (p.previousSibling !== tb || p.parentNode !== tb.parentNode) tb.parentNode.insertBefore(p, tb.nextSibling);
            } else if (p.parentNode !== this.root || this.root.firstChild !== p) this.root.insertBefore(p, this.root.firstChild);
            return p;
        }
        _initCompact() {
            this._compact = false;
            if (typeof G.matchMedia !== "function") return;
            const mq = G.matchMedia("(max-width: " + (this.opts.compactBelow - 0.02) + "px)");
            this._mq = mq;
            this._onMq = () => this._setCompact(mq.matches);
            if (mq.addEventListener) mq.addEventListener("change", this._onMq); else if (mq.addListener) mq.addListener(this._onMq);
            this._setCompact(mq.matches);
        }
        _setCompact(on) {
            on = !!on;
            if (on === this._compact) return;
            this._own(() => {
                this._compact = on;
                this.root.classList.toggle("hub-grid-compact", on);
                if (on) { this._ensurePanel(); this._addToggle(); }
                else {
                    if (this._panel && this._panel.parentNode) this._panel.parentNode.removeChild(this._panel);
                    this._panel = null;
                    if (this._toggle && this._toggle.parentNode) this._toggle.parentNode.removeChild(this._toggle);
                    this._toggle = null;
                }
                this._placeControls();
                this._applyHidden();
                this._refreshUI();
            });
            this._schedLayout();
        }
        _schedLayout() {
            if (this._layoutQueued) return;
            this._layoutQueued = true;
            const run = () => { this._layoutQueued = false; if (this._alive) this._layoutActions(); };
            if (typeof G.requestAnimationFrame === "function") G.requestAnimationFrame(run); else setTimeout(run, 16);
        }
        _layoutActions() {
            const a = this._actions;
            if (!a) return;
            this._own(() => {
                const list = this._ovfList;
                if (Pop.cur && Pop.cur.content === list) Pop.close(true);
                if (this._more && this._more.parentNode) this._more.parentNode.removeChild(this._more);
                const items = this._actItems;
                Array.from(a.children).forEach((c) => { if (items.indexOf(c) < 0) items.push(c); });
                items.forEach((el) => a.appendChild(el));
                if (a.scrollWidth <= a.clientWidth + 1) return;
                if (!this._more) {
                    const m = mk("button", "btn btn-sm btn-outline-secondary hub-grid-more", ICON.dots);
                    m.type = "button";
                    m.title = "Thêm";
                    m.setAttribute("aria-label", "Thêm");
                    m.addEventListener("click", () => Pop.open(m, this._ovfList, { owner: this, className: "hub-grid-menu-pop" }));
                    this._more = m;
                }
                a.appendChild(this._more);
                for (let i = items.length - 1; i >= 0 && a.scrollWidth > a.clientWidth + 1; i--) {
                    list.insertBefore(items[i], list.firstChild);
                }
                if (!list.children.length && this._more.parentNode) this._more.parentNode.removeChild(this._more);
            });
        }

        // ---------------------------------------------------------------- public API
        setFilter(key, value, o) {
            o = o || {};
            const col = this._col(key), f = this._f[key], ctl = this._ctl[key];
            if (!col || !col.type || !f) return this;
            this._own(() => {
                f.value = value == null ? "" : String(value);
                if (col.type === "number") f.value = asTyped(f.value);
                f.value2 = o.value2 == null ? "" : String(o.value2);
                if (o.op && col.ops.indexOf(o.op) >= 0) f.op = o.op;
                if (col.type === "select" && f.value !== "" && ctl) this._fillSelect(ctl, col.options);
            });
            this._commit(!!o.silent);
            return this;
        }
        clear(key, o) {
            const col = this._col(key), f = this._f[key];
            if (!col || !f) return this;
            f.value = ""; f.value2 = ""; f.op = col.defaultOp;
            this._commit(!!(o && o.silent));
            return this;
        }
        reset(o) {
            this._check();
            this._cols.forEach((c) => {
                const f = this._f[c.key], d = this._defaults[c.key];
                if (f) { f.value = d ? d.value : ""; f.value2 = d ? d.value2 : ""; f.op = c.defaultOp; }
            });
            this._sort = parseSortSpec(this.opts.defaultSort);
            this._commit(!!(o && o.silent));
            return this;
        }
        setOptions(key, options) {
            const col = this._col(key), ctl = this._ctl[key];
            if (!col || col.type !== "select" || !ctl) return this;
            this._own(() => { col.options = normOptions(options); this._fillSelect(ctl, col.options); });
            return this;
        }
        rebind() { this._rebindWithFocus(); return this; }
        apply() {
            this._own(() => { this._applyHidden(); this._refreshUI(); if (this.mode === "client") this._applyClient(); });
            return this;
        }
        isBusy() {
            const a = document.activeElement;
            if (a && (this.root.contains(a) || (this._panel && this._panel.contains(a))) && a.closest && a.closest(".hub-grid-f")) return true;
            if (Object.keys(this._ctl).some((k) => this._ctl[k].t)) return true;
            return !!(Pop.cur && Pop.cur.owner === this);
        }
        destroy() {
            if (!this._alive) return;
            this._alive = false;
            if (this._mo) this._mo.disconnect();
            if (this._ro) this._ro.disconnect();
            if (this._onWinResize) G.removeEventListener("resize", this._onWinResize);
            if (this._mq) { if (this._mq.removeEventListener) this._mq.removeEventListener("change", this._onMq); else if (this._mq.removeListener) this._mq.removeListener(this._onMq); }
            this.root.removeEventListener("click", this._onClick);
            this.root.removeEventListener("focusin", this._onFocusIn);
            this.root.removeEventListener("focusout", this._onFocusOut);
            clearTimeout(this._applyTimer);
            clearTimeout(this._loadTimer);
            if (this._onHash) G.removeEventListener("hashchange", this._onHash);
            this.root.classList.remove("is-loading");
            this.root.removeAttribute("aria-busy");
            if (Pop.cur && Pop.cur.owner === this) Pop.close(true);
            const rm = (n) => { if (n && n.parentNode) n.parentNode.removeChild(n); };
            // give moved overflow buttons back to the toolbar
            if (this._actions) (this._actItems || []).forEach((el) => this._actions.appendChild(el));
            rm(this._resetBtn); rm(this._more); rm(this._tools); rm(this._panel); rm(this.filterRow); rm(this._style);
            if (this.toolbar && this.toolbar.parentNode === this.root && !this.toolbar.children.length) rm(this.toolbar);
            if (this.table) {
                this.table.classList.remove("hub-grid-table");
                Array.from(this.table.querySelectorAll(".hub-grid-norows")).forEach(rm);
                Array.from(this.table.querySelectorAll("tr[hidden]")).forEach((r) => { r.hidden = false; });
                Array.from(this.table.querySelectorAll("[data-hub-colspan]")).forEach((c) => {
                    c.colSpan = Number(c.getAttribute("data-hub-colspan")) || 1; c.hidden = false; c.removeAttribute("data-hub-colspan");
                });
            }
            (this._cols || []).forEach((c) => {
                c.th.classList.remove("hub-grid-sortable", "is-asc", "is-desc");
                rm(c.th.querySelector(".hub-grid-sorticon"));
            });
            this.root.classList.remove("hub-grid", "hub-grid-compact");
            this.root.removeAttribute("data-hub-grid-id");
            delete this.root.__hubGrid;
            INSTANCES.delete(this);
        }
    }

    const HubGrid = {
        init(root, opts) {
            if (typeof root === "string") root = document.querySelector(root);
            if (!root) return null;
            return root.__hubGrid || new Grid(root, opts);
        },
        get(root) {
            if (typeof root === "string") root = document.querySelector(root);
            return (root && root.__hubGrid) || null;
        },
        /** Busy state of a server-mode grid (grid, root element or selector); `on` omitted = read. */
        loading(target, on) {
            const g = target instanceof Grid ? target : HubGrid.get(target);
            return g ? g.loading(on) : null;
        },
        /** Navigation used by urlMode "reload" (overridable seam for tests). */
        _navigate(url) { G.location.assign(String(url)); },
        anyBusy() {
            if (Pop.cur) return true;
            for (const g of INSTANCES) if (g.isBusy()) return true;
            return false;
        },
        match,
        toParams,
        fromParams,
        parseColumns,
        parseNumber: parseNum,
    };

    if (HAS_DOM) {
        const autoInit = () => {
            document.querySelectorAll("[data-hub-grid]").forEach((el) => {
                if (!el.__hubGrid) { try { HubGrid.init(el); } catch (e) { if (G.console) G.console.error(e); } }
            });
        };
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", autoInit);
        else autoInit();
    }

    if (typeof window !== "undefined") {
        window.HubGrid = HubGrid;
        window.HubDateRange = HubDateRange;
    }
    if (typeof module !== "undefined" && module.exports) module.exports = { HubGrid, HubDateRange };
})();
