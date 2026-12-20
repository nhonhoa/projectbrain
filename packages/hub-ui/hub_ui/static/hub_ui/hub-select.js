/* ==========================================================================
   HubSelect (hub-ui 2.6.0) - standalone: needs neither hub-ui.js nor hub-grid.js nor jQuery.
   Row-selection column for a table: a "select all / none" checkbox in the header, a bulk bar, a counter.

   Markup (all declarative):
     <table data-hub-select="input.row-cb" data-hub-select-bar="#bar" data-hub-select-count="#n"
            [data-hub-select-scope="visible|filter"] [data-hub-select-ids-url="/path"]
            [data-hub-select-grid="#gridRoot"]>
       <thead><tr><th data-hub-select-all></th>...</tr></thead>
       <tbody><tr><td><input type="checkbox" class="row-cb" value="123"></td>...</tr></tbody></table>
   - `data-hub-select` = CSS selector of the row checkboxes; the value of a row is `input.value`.
   - `th[data-hub-select-all]` receives the checkbox. Any other element with `data-hub-select-all` and
     `data-hub-select-for="#tableId"` (cards on a phone...) drives the same table; if it is itself a checkbox
     it is used as is, otherwise a checkbox is put inside it.
   - Bar (`data-hub-select-bar`): shown (attribute `hidden` + inline display) only while something is selected.
     Count (`data-hub-select-count`): text "Đã chọn N" (+ " (theo bộ lọc)" in scope filter).
   "Shown" = no `hidden` / display:none on the checkbox or an ancestor, and (when the page has a layout) the
   checkbox has a box, so a table and a card layout in one frame, one of them hidden by a class or media query,
   do not count a row twice; twin checkboxes with the same value are kept equal and counted once. A resize
   (debounced) recounts.
   Scopes:
     visible (default)  "select all" ticks the rows that are shown, enabled and have a checkbox. The state IS
                        the DOM: rows loaded later are not selected, a replaced tbody loses its ticks.
     filter             "select all" selects EVERY row matching the current filter, loaded or not: GET
                        `data-hub-select-ids-url` with the params of the HubGrid around the table (grid.params(),
                        fixedParams included), answer `{"ids": [...], "total": N}`. The selection is a Set of
                        strings; rows loaded later are ticked when their value is in it.
   A change of the grid filters (`hubgrid:change`, not the initial one) clears the selection.
   API: HubSelect.get(tableOrSelector) -> array of strings; HubSelect.clear(tableOrSelector);
        HubSelect.init(root) (dynamic markup; tables added to the page later are also found by an observer).
   Events on the table (bubbles): `hub-select:change` detail {count, values, scope};
        `hub-select:error` detail {error} (the ids request failed, the selection is unchanged).
   ========================================================================== */
(function () {
    "use strict";

    const G = typeof window !== "undefined" ? window : globalThis;
    const HAS_DOM = typeof document !== "undefined";
    const TABLE_SEL = "[data-hub-select]";
    const CB_ATTR = "data-hub-select-cb";   // marks the header checkboxes created by this module

    function $(sel, from) {
        if (!sel) return null;
        try { return (from || document).querySelector(sel); } catch (e) { return null; }
    }
    function tableOf(target) {
        if (typeof target === "string") target = $(target);
        return target && target.matches && target.matches(TABLE_SEL) ? target : null;
    }
    function emit(el, name, detail) {
        el.dispatchEvent(new G.CustomEvent(name, { detail, bubbles: true }));
    }

    // ------------------------------------------------------------------ state
    function stateOf(table) {
        let st = table.__hubSelect;
        if (!st) {
            st = table.__hubSelect = {
                set: new Set(), total: null, ver: 0, token: 0, busy: false,
                sig: scopeOf(table) === "filter" ? "0:0" : "",   // "nothing selected": the first paint is no change
            };
        }
        return st;
    }
    const scopeOf = (table) => (table.getAttribute("data-hub-select-scope") === "filter" ? "filter" : "visible");
    const rowSel = (table) => table.getAttribute("data-hub-select") || "input[type=checkbox]";
    const rowBoxes = (table) => Array.from(table.querySelectorAll(rowSel(table)));
    const enabled = (cb) => !cb.disabled;
    /** Inline hiding: `hidden` or style display:none on the checkbox or an ancestor up to the table (HubGrid hides rows). */
    function inlineShown(cb, table) {
        for (let n = cb; n && n !== table; n = n.parentNode) {
            if (n.hidden || (n.style && n.style.display === "none")) return false;
        }
        return true;
    }
    /** Does the page compute a layout for this table? False in jsdom or when the table itself is not rendered
     *  (hidden tab): then only the inline check above decides. */
    const hasLayout = (table) => typeof table.getClientRects === "function" && table.getClientRects().length > 0;
    /** A checkbox counts as shown when no inline hiding applies AND, where there is a layout, it has a box
     *  (`getClientRects().length > 0`: false for `d-none`, a media query, a collapsed tab... of itself or an ancestor).
     *  This is what lets a table and a card layout share one frame and one checkbox class. */
    function shown(cb, table, layout) {
        if (!inlineShown(cb, table)) return false;
        return !layout || cb.getClientRects().length > 0;
    }
    const selectable = (table) => {
        const layout = hasLayout(table);
        return rowBoxes(table).filter((cb) => enabled(cb) && shown(cb, table, layout));
    };
    /** Visible scope: a row drawn twice (table + card) keeps its twins equal, so the hidden twin follows the shown one. */
    function syncTwins(table) {
        const layout = hasLayout(table);
        const state = new Map();
        const hiddenOnes = [];
        rowBoxes(table).forEach((cb) => {
            if (!enabled(cb)) return;
            if (shown(cb, table, layout)) { if (cb.checked || !state.has(String(cb.value))) state.set(String(cb.value), cb.checked); }
            else hiddenOnes.push(cb);
        });
        hiddenOnes.forEach((cb) => { const v = String(cb.value); if (state.has(v)) cb.checked = state.get(v); });
    }

    /** Header controls of a table: the `[data-hub-select-all]` inside it plus those pointing to it by id. */
    function headers(table) {
        const out = Array.from(table.querySelectorAll("[data-hub-select-all]"));
        if (HAS_DOM) {
            document.querySelectorAll("[data-hub-select-for]").forEach((el) => {
                if (el.hasAttribute("data-hub-select-all") && $(el.getAttribute("data-hub-select-for")) === table
                    && out.indexOf(el) < 0) out.push(el);
            });
        }
        return out;
    }
    /** The checkbox of a header control, created when missing. */
    function headerBox(el) {
        if (el.tagName === "INPUT") { el.setAttribute(CB_ATTR, ""); return el; }
        let cb = el.querySelector("input[" + CB_ATTR + "]");
        if (!cb) {
            cb = document.createElement("input");
            cb.type = "checkbox";
            cb.className = "form-check-input hub-select-all-cb";
            cb.setAttribute(CB_ATTR, "");
            cb.setAttribute("aria-label", "Chọn tất cả");
            el.appendChild(cb);
        }
        return cb;
    }
    /** Table that a header checkbox belongs to. */
    function tableOfHeader(cb) {
        const own = cb.closest("[data-hub-select-for]");
        if (own) return $(own.getAttribute("data-hub-select-for")) || null;
        return cb.closest(TABLE_SEL);
    }

    // ------------------------------------------------------------------ read / write the selection
    function values(table) {
        const st = stateOf(table);
        if (scopeOf(table) === "filter") return Array.from(st.set);
        const seen = new Set();   // the same value drawn twice (table + cards) counts once
        rowBoxes(table).forEach((cb) => { if (cb.checked && enabled(cb)) seen.add(String(cb.value)); });
        return Array.from(seen);
    }
    /** Filter scope: make the row checkboxes mirror the Set. */
    function mirror(table) {
        const st = stateOf(table);
        rowBoxes(table).forEach((cb) => { if (enabled(cb)) cb.checked = st.set.has(String(cb.value)); });
    }

    /** Repaint header checkboxes, bar and counter; emit `hub-select:change` when the selection changed. */
    function refresh(table, force) {
        const st = stateOf(table);
        const scope = scopeOf(table);
        if (scope === "filter") mirror(table); else syncTwins(table);
        const vals = values(table);
        const n = vals.length;
        const rows = selectable(table);
        const ticked = rows.filter((cb) => cb.checked).length;
        let all;
        if (scope === "filter") {
            const known = st.total != null;
            all = n > 0 && ticked === rows.length && (known ? n >= st.total : rows.length > 0);
        } else {
            all = rows.length > 0 && ticked === rows.length;
        }
        const some = n > 0 && !all;
        const usable = rows.length > 0 || n > 0;
        headers(table).forEach((el) => {
            const cb = headerBox(el);
            cb.checked = all;
            cb.indeterminate = some;
            cb.disabled = !usable || st.busy;
            if (st.busy) cb.setAttribute("aria-busy", "true"); else cb.removeAttribute("aria-busy");
        });
        const bar = $(table.getAttribute("data-hub-select-bar"));
        if (bar) {
            bar.hidden = n === 0;
            if (n === 0) bar.style.display = "none"; else bar.style.display = "";
        }
        const count = $(table.getAttribute("data-hub-select-count"));
        if (count) count.textContent = "Đã chọn " + n + (scope === "filter" && n > 0 ? " (theo bộ lọc)" : "");
        const sig = scope === "filter" ? st.ver + ":" + n : vals.join("\u0001");
        if (force || sig !== st.sig) {
            st.sig = sig;
            emit(table, "hub-select:change", { count: n, values: vals, scope });
        }
    }

    function clear(target) {
        const table = tableOf(target);
        if (!table) return;
        const st = stateOf(table);
        st.token++;            // drop an ids request still in flight
        st.busy = false;
        st.set.clear();
        st.total = null;
        st.ver++;
        rowBoxes(table).forEach((cb) => { cb.checked = false; });
        refresh(table, false);
    }

    // ------------------------------------------------------------------ filter scope: ids from the server
    /** URL of the ids request: the page's endpoint + the current HubGrid params (fixedParams included). */
    function idsUrl(table) {
        const u = new URL(table.getAttribute("data-hub-select-ids-url"), G.location.href);
        const rootEl = $(table.getAttribute("data-hub-select-grid")) || table.closest("[data-hub-grid]");
        const grid = rootEl && rootEl.__hubGrid;
        if (grid && typeof grid.params === "function") {
            grid.params().forEach((v, k) => u.searchParams.set(k, v));
        }
        return u.toString();
    }
    function fail(table, st, err) {
        st.busy = false;
        refresh(table, false);
        emit(table, "hub-select:error", { error: err });
    }
    function selectAllByFilter(table) {
        const st = stateOf(table);
        if (!table.getAttribute("data-hub-select-ids-url")) {   // no endpoint: the loaded rows only, still in the Set
            selectable(table).forEach((cb) => st.set.add(String(cb.value)));
            st.total = null;
            st.ver++;
            refresh(table, false);
            return;
        }
        if (typeof G.fetch !== "function") { fail(table, st, new Error("fetch is not available")); return; }
        const token = ++st.token;
        st.busy = true;
        refresh(table, false);
        let url;
        try { url = idsUrl(table); } catch (e) { fail(table, st, e); return; }
        G.fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" } })
            .then((r) => {
                if (!r.ok) throw new Error("HTTP " + r.status);
                return r.json();
            })
            .then((body) => {
                if (token !== st.token) return;     // the filters changed or clear() ran meanwhile
                if (!body || !Array.isArray(body.ids)) throw new Error("answer without ids");
                st.set = new Set(body.ids.map(String));
                st.total = typeof body.total === "number" ? body.total : st.set.size;
                st.busy = false;
                st.ver++;
                refresh(table, false);
            })
            .catch((err) => { if (token === st.token) fail(table, st, err); });
    }

    // ------------------------------------------------------------------ user actions (delegated)
    function onHeaderToggle(table, cb) {
        const st = stateOf(table);
        if (st.busy) return;
        // The click already flipped the box: checked now = it was unchecked or indeterminate (select all),
        // unchecked now = it was fully checked (select none).
        if (cb.checked) {
            if (scopeOf(table) === "filter") selectAllByFilter(table);
            else { selectable(table).forEach((r) => { r.checked = true; }); refresh(table, false); }
            return;
        }
        if (scopeOf(table) === "filter") {
            st.token++;
            st.set.clear();
            st.total = null;
            st.ver++;
        } else {
            selectable(table).forEach((r) => { r.checked = false; });
        }
        refresh(table, false);
    }
    function onRowToggle(table, cb) {
        if (scopeOf(table) === "filter") {
            const st = stateOf(table);
            if (cb.checked) st.set.add(String(cb.value)); else st.set.delete(String(cb.value));
            st.ver++;
        }
        refresh(table, false);
    }

    if (HAS_DOM) {
        document.addEventListener("change", (e) => {
            const t = e.target;
            if (!t || t.tagName !== "INPUT") return;
            if (t.hasAttribute(CB_ATTR)) {
                const table = tableOfHeader(t);
                if (table) onHeaderToggle(table, t);
                return;
            }
            const table = t.closest(TABLE_SEL);
            if (table && t.matches(rowSel(table))) onRowToggle(table, t);
        });
        // Grid filters changed: the selection described the old result, drop it. The initial emit is skipped.
        document.addEventListener("hubgrid:change", (e) => {
            if (e.detail && e.detail.initial) return;
            const root = e.target;
            document.querySelectorAll(TABLE_SEL).forEach((table) => {
                const owner = $(table.getAttribute("data-hub-select-grid")) || table.closest("[data-hub-grid]");
                if (owner === root || (!owner && root.contains && root.contains(table))) clear(table);
            });
        });
    }

    // The layout can change without any DOM change (resize, media query: table <-> cards): recount, debounced.
    if (HAS_DOM && typeof G.addEventListener === "function") {
        let rt = null;
        G.addEventListener("resize", () => {
            clearTimeout(rt);
            rt = setTimeout(() => document.querySelectorAll(TABLE_SEL).forEach((t) => refresh(t, false)), 120);
        });
    }

    // ------------------------------------------------------------------ init + observer
    function init(root) {
        if (!HAS_DOM) return;
        root = root || document;
        const list = Array.from(root.querySelectorAll ? root.querySelectorAll(TABLE_SEL) : []);
        if (root.matches && root.matches(TABLE_SEL)) list.unshift(root);
        list.forEach((table) => { stateOf(table); refresh(table, false); });
    }

    // One observer for the page: new tables get initialised, and any change of rows inside a selection table
    // (lazy-loaded chunk, tbody replaced, row removed) repaints its header / bar / counter after the batch.
    let pending = null;
    function schedule(table) {
        if (!pending) {
            pending = new Set();
            Promise.resolve().then(() => {
                const batch = pending;
                pending = null;
                batch.forEach((t) => { if (t.isConnected) refresh(t, false); });
            });
        }
        pending.add(table);
    }
    function observe() {
        if (typeof MutationObserver === "undefined" || !document.body) return;
        new MutationObserver((records) => {
            records.forEach((rec) => {
                const host = rec.target.nodeType === 1 ? rec.target : rec.target.parentNode;
                const own = host && host.closest ? host.closest(TABLE_SEL) : null;
                if (own) schedule(own);
                rec.addedNodes.forEach((n) => {
                    if (n.nodeType !== 1) return;
                    if (n.matches(TABLE_SEL)) schedule(n);
                    n.querySelectorAll(TABLE_SEL).forEach(schedule);
                });
            });
        }).observe(document.body, { childList: true, subtree: true });
    }

    const HubSelect = {
        init,
        /** Selected values (strings) of a table (element or selector). */
        get(target) {
            const table = tableOf(target);
            return table ? values(table) : [];
        },
        clear,
    };

    if (HAS_DOM) {
        const boot = () => { init(document); observe(); };
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
        else boot();
    }
    if (typeof window !== "undefined") window.HubSelect = HubSelect;
    if (typeof module !== "undefined" && module.exports) module.exports = { HubSelect };
})();
