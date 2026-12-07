// jsdom tests for hub-grid.js. Usage: node run_grid.js <hub-grid.js>   (NODE_PATH must reach jsdom)
// Prints a JSON array [{name, ok, err}]; test_grid_js.py turns each entry into a pytest case.
const fs = require("fs");
const assert0 = require("assert");
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x));
const assert = Object.assign((...a) => assert0(...a), assert0, {
    deepStrictEqual: (a, b, m) => assert0.deepStrictEqual(plain(a), plain(b), m),
});
const { JSDOM } = require("jsdom");
const code = fs.readFileSync(process.argv[2], "utf8");

const results = [];
const tests = [];
const test = (name, fn) => tests.push([name, fn]);

function make(html, url) {
    const dom = new JSDOM(`<!doctype html><html><head></head><body>${html || ""}</body></html>`,
        { url: url || "http://localhost/list?keep=1&after=5&q=old", runScripts: "outside-only" });
    dom.window.eval(code);
    return dom.window;
}
const tick = (w, ms) => new Promise((r) => w.setTimeout(r, ms || 0));

const INNER = `
 <table><thead><tr>
  <th data-rownum>#</th>
  <th data-key="date" data-filter="daterange" data-sort="date">Ngày</th>
  <th data-key="store" data-filter="select" data-options='["CH01","CH02"]'>Cửa hàng</th>
  <th data-key="name" data-filter="text" data-sort>Tên</th>
  <th data-key="amt" data-filter="number" data-sort="num">Tiền</th>
  <th></th>
 </tr></thead>
 <tbody>
  <tr><td></td><td data-value="2026-12-03T08:00:00">03/12 08:00</td><td>CH01</td><td>Xăng A95</td><td>1.500.000</td><td>x</td></tr>
  <tr><td></td><td data-value="2026-12-01T09:30:00">01/12 09:30</td><td>CH02</td><td>Dầu DO</td><td>250.000</td><td>x</td></tr>
  <tr><td></td><td data-value="2026-12-05T17:00:00">05/12 17:00</td><td>CH01</td><td>Dầu hỏa</td><td>3.000</td><td>x</td></tr>
 </tbody>
 <tfoot><tr><td colspan="4">Tổng</td><td>1</td><td></td></tr></tfoot>
 </table>`;
const TABLE = `<div id="g">${INNER}</div>`;
const names = (w) => Array.from(w.document.querySelectorAll("#g tbody tr:not(.hub-grid-norows)"))
    .map((r) => r.children[3].textContent);
const visible = (w) => Array.from(w.document.querySelectorAll("#g tbody tr:not(.hub-grid-norows)"))
    .filter((r) => !r.hidden).map((r) => r.children[3].textContent);
const ctlId = (g, key) => "hub-grid-" + g.id + "-" + key;

// ------------------------------------------------------------------ pure helpers
test("match text with Vietnamese diacritics and ops", () => {
    const { HubGrid } = make();
    const m = (op, cell, v) => HubGrid.match("text", op, cell, { value: v });
    assert(m("contains", "Dầu hỏa", "dau"));
    assert(m("contains", "Dầu hỏa", "HỎA"));
    assert(m("contains", "Đường", "duong"));
    assert(!m("contains", "Xăng", "dau"));
    assert(m("notContains", "Xăng", "dau") && !m("notContains", "Dầu", "dau"));
    assert(m("equals", " Xăng A95 ", "xang a95") && !m("equals", "Xăng A95 x", "xang a95"));
    assert(m("startsWith", "Xăng A95", "xang") && !m("startsWith", "Xăng A95", "a95"));
    assert(m("endsWith", "Xăng A95", "a95") && !m("endsWith", "Xăng A95", "xang"));
    assert(m("contains", "anything", ""));
});
test("match number with Vietnamese and plain formats", () => {
    const { HubGrid } = make();
    const m = (op, cell, v) => HubGrid.match("number", op, cell, { value: v });
    assert(m("eq", "1.234,5", "1234.5") && m("eq", "1234.5", "1.234,5"));
    assert(m("eq", "1.500.000 ₫", "1500000"));
    assert(m("ne", "10", "11") && !m("ne", "10", "10"));
    assert(m("gt", "11", "10") && !m("gt", "10", "10"));
    assert(m("gte", "10", "10") && !m("gte", "9", "10"));
    assert(m("lt", "9", "10") && !m("lt", "10", "10"));
    assert(m("lte", "10", "10") && !m("lte", "11", "10"));
    assert(!m("eq", "abc", "10") && m("ne", "abc", "10"));
    assert(m("eq", "abc", ""));
});
test("match select and date", () => {
    const { HubGrid } = make();
    assert(HubGrid.match("select", "", " CH01 ", { value: "CH01" }));
    assert(!HubGrid.match("select", "", "CH02", { value: "CH01" }));
    assert(HubGrid.match("select", "", "CH02", { value: "" }));
    assert(HubGrid.match("date", "", "2026-12-05T10:00:00", { value: "2026-12-05" }));
    assert(!HubGrid.match("date", "", "2026-12-06", { value: "2026-12-05" }));
    assert(HubGrid.match("date", "", "05/12/2026", { value: "2026-12-05" }));
});
test("match daterange and datetimerange inclusive bounds", () => {
    const { HubGrid } = make();
    const dr = (cell, a, b) => HubGrid.match("daterange", "", cell, { value: a, value2: b });
    assert(dr("2026-12-01", "2026-12-01", "2026-12-05") && dr("2026-12-05", "2026-12-01", "2026-12-05"));
    assert(!dr("2026-11-30", "2026-12-01", "2026-12-05") && !dr("2026-12-06", "2026-12-01", "2026-12-05"));
    assert(dr("2026-12-05T23:59:59", "2026-12-01", "2026-12-05"));
    assert(dr("2026-12-09", "2026-12-01", "") && dr("2026-11-01", "", "2026-12-01"));
    const dt = (cell, a, b) => HubGrid.match("datetimerange", "", cell, { value: a, value2: b });
    assert(dt("2026-12-01T08:00:00", "2026-12-01T08:00:00", "2026-12-01T09:00:00"));
    assert(!dt("2026-12-01T07:59:59", "2026-12-01T08:00:00", "2026-12-01T09:00:00"));
    assert(!dt("2026-12-01T09:00:01", "2026-12-01T08:00:00", "2026-12-01T09:00:00"));
    assert(dt("2026-12-01", "2026-12-01T08:00:00", "2026-12-01T09:00:00"));
    assert(dt("01/12/2026 08:30", "2026-12-01T08:00:00", "2026-12-01T09:00:00"));
});

const COLS_HTML = `<table><thead><tr>
 <th data-key="q" data-filter="text" data-param="search" data-param-op="search_op" data-ops="contains,equals,startsWith">Q</th>
 <th data-key="n" data-filter="number" data-param="amount" data-param-op="amount_op">N</th>
 <th data-key="s" data-filter="select" data-options='[["a","A"],{"value":"b","label":"B"}]' data-all-value="*">S</th>
 <th data-key="d" data-filter="date">D</th>
 <th data-key="r" data-filter="datetimerange" data-param-from="r1" data-param-to="r2">R</th>
 <th data-key="t" data-sort>T</th>
 </tr></thead></table>`;
test("toParams / fromParams round trip", () => {
    const w = make(COLS_HTML);
    const { HubGrid } = w;
    const cols = HubGrid.parseColumns(w.document.querySelector("thead tr"));
    const opts = { sortParam: "sort", defaultSort: "-t", fixedParams: { store: "CH01" } };
    const state = {
        filters: {
            q: { op: "startsWith", value: " xăng ", value2: "" }, n: { op: "gte", value: "1.234,5", value2: "" },
            s: { op: "", value: "b", value2: "" }, d: { op: "", value: "2026-12-05", value2: "" },
            r: { op: "", value: "2026-12-01T00:00:00", value2: "2026-12-05T23:59:59" },
        },
        sort: { key: "t", dir: "asc" },
    };
    const p = HubGrid.toParams(cols, state, opts);
    assert.strictEqual(p.get("search"), "xăng");
    assert.strictEqual(p.get("search_op"), "startsWith");
    assert.strictEqual(p.get("amount"), "1234.5");
    assert.strictEqual(p.get("amount_op"), "gte");
    assert.strictEqual(p.get("s"), "b");
    assert.strictEqual(p.get("r1"), "2026-12-01T00:00:00");
    assert.strictEqual(p.get("r2"), "2026-12-05T23:59:59");
    assert.strictEqual(p.get("sort"), "t");
    assert.strictEqual(p.get("store"), "CH01");
    const back = HubGrid.fromParams(cols, p.toString(), opts);
    assert.strictEqual(back.filters.q.op, "startsWith");
    assert.strictEqual(back.filters.q.value, "xăng");
    assert.strictEqual(back.filters.n.op, "gte");
    assert.strictEqual(back.filters.n.value, "1234.5");
    assert.strictEqual(back.filters.r.value2, "2026-12-05T23:59:59");
    assert.deepStrictEqual(back.sort, { key: "t", dir: "asc" });
    const p2 = HubGrid.toParams(cols, { filters: { q: { op: "contains", value: "a" } }, sort: { key: "t", dir: "desc" } }, opts);
    assert(!p2.has("search_op") && !p2.has("sort"));
    assert.deepStrictEqual(HubGrid.fromParams(cols, p2, opts).sort, { key: "t", dir: "desc" });
    const p3 = HubGrid.toParams(cols, { filters: { s: { value: "*" } }, sort: null }, {});
    assert(!p3.has("s"));
    const f4 = HubGrid.fromParams(cols, "search=x&search_op=bogus&sort=q", {});
    assert.strictEqual(f4.filters.q.op, "contains");
    assert.strictEqual(f4.sort, null);
});

test("HubDateRange format / parse", () => {
    const { HubDateRange: D } = make();
    const yr = new Date().getFullYear();
    assert.strictEqual(D.format("date", "2026-12-05"), "05/12/2026");
    assert.strictEqual(D.format("daterange", "2026-12-01", "2026-12-05"), "01/12/2026 – 05/12/2026");
    assert.strictEqual(D.format("daterange", "2026-12-05", "2026-12-05"), "05/12/2026");
    assert.strictEqual(D.format("daterange", "2026-12-01", ""), "Từ 01/12/2026");
    assert.strictEqual(D.format("daterange", "", "2026-12-05"), "Đến 05/12/2026");
    assert.strictEqual(D.format("datetimerange", `${yr}-12-01T00:00:00`, `${yr}-12-05T23:59:59`), "01/12 00:00 – 05/12 23:59");
    assert.strictEqual(D.format("datetimerange", "2020-12-01T00:00:00", `${yr}-12-05T23:59:59`),
        `01/12/2020 00:00 – 05/12/${yr} 23:59`);
    assert.strictEqual(D.format("date", ""), "");
    assert.strictEqual(D.parse("05/12/2026"), "2026-12-05");
    assert.strictEqual(D.parse("5/1/2026 7:05"), "2026-01-05T07:05:00");
    assert.strictEqual(D.parse("05/12/2026 23:59:58"), "2026-12-05T23:59:58");
    assert.strictEqual(D.parse("31/02/2026"), null);
    assert.strictEqual(D.parse("05/12/2026 25:00"), null);
    assert.strictEqual(D.parse("abc"), null);
});

// ------------------------------------------------------------------ client mode
test("client filter hides rows, renumbers, shows norows", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    assert.strictEqual(w.HubGrid.get(w.document.getElementById("g")), g);
    assert.strictEqual(w.document.querySelectorAll("tr.hub-grid-filter-row th").length, 6);
    g.setFilter("name", "dau");
    assert.deepStrictEqual(visible(w), ["Dầu DO", "Dầu hỏa"]);
    const nums = Array.from(w.document.querySelectorAll("#g tbody tr")).filter((r) => !r.hidden).map((r) => r.children[0].textContent);
    assert.deepStrictEqual(nums, ["1", "2"]);
    assert.strictEqual(g.shown, 2);
    assert.strictEqual(g.total, 3);
    assert(w.document.querySelector("#g tr.hub-grid-filter-row .hub-grid-fbtn.is-active"));
    g.setFilter("amt", "5000", { op: "gt" });
    assert.deepStrictEqual(visible(w), ["Dầu DO"]);
    g.setFilter("store", "CH01");
    assert.strictEqual(w.document.querySelectorAll("#g tr.hub-grid-norows").length, 1);
    assert.strictEqual(w.document.querySelector("#g tr.hub-grid-norows td").textContent, "Không có dòng nào khớp bộ lọc.");
    g.clear("store");
    g.clear("amt");
    assert.strictEqual(w.document.querySelectorAll("#g tr.hub-grid-norows").length, 0);
    g.setFilter("date", "2026-12-02", { value2: "2026-12-04" });
    assert.deepStrictEqual(visible(w), []);
    g.clear("name");
    assert.deepStrictEqual(visible(w), ["Xăng A95"]);
    g.reset();
    assert.strictEqual(visible(w).length, 3);
    assert.deepStrictEqual(g.state, { filters: {}, sort: null });
});
test("typing applies after debounce, Enter immediately, Esc clears", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const inp = w.document.getElementById(ctlId(g, "name"));
    inp.value = "xang";
    inp.dispatchEvent(new w.Event("input", { bubbles: true }));
    assert.strictEqual(visible(w).length, 3);
    assert(g.isBusy());
    await tick(w, 480);
    assert.deepStrictEqual(visible(w), ["Xăng A95"]);
    inp.value = "do";
    inp.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    assert.deepStrictEqual(visible(w), ["Dầu DO"]);
    inp.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    assert.strictEqual(inp.value, "");
    assert.strictEqual(visible(w).length, 3);
});
test("sort asc / desc / none restores order; one sort at a time", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const th = (k) => w.document.querySelector(`#g thead tr:first-child th[data-key="${k}"]`);
    const orig = names(w);
    th("name").click();
    assert.deepStrictEqual(names(w), ["Dầu DO", "Dầu hỏa", "Xăng A95"]);
    assert(th("name").classList.contains("is-asc"));
    th("name").click();
    assert.deepStrictEqual(names(w), ["Xăng A95", "Dầu hỏa", "Dầu DO"]);
    th("amt").click();
    assert(!th("name").classList.contains("is-desc") && th("amt").classList.contains("is-asc"));
    assert.deepStrictEqual(names(w), ["Dầu hỏa", "Dầu DO", "Xăng A95"]);
    th("amt").click();
    th("amt").click();
    assert.deepStrictEqual(names(w), orig);
    assert.strictEqual(g.state.sort, null);
    th("date").click();
    assert.deepStrictEqual(names(w), ["Dầu DO", "Xăng A95", "Dầu hỏa"]);
    assert(th("name").querySelector("svg"));
});
test("hiding a column writes a style rule and recomputes tfoot colspan", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g", { storeKey: "t1" });
    g._hidden.add("name");
    g._hidden.add("amt");
    g.apply();
    const style = w.document.querySelector(`style[data-hub-grid-style="${g.id}"]`).textContent;
    assert(style.includes(":nth-child(4)") && style.includes(":nth-child(5)"));
    assert(style.includes(".hub-grid-table > thead > tr > :nth-child(4)"));
    assert(style.includes(".hub-grid-table > tbody > tr"));
    const cells = w.document.querySelectorAll("#g tfoot td");
    assert.strictEqual(cells[0].colSpan, 3);
    assert.strictEqual(cells[1].hidden, true);
    g._hidden.delete("name");
    g.apply();
    assert.strictEqual(cells[0].colSpan, 4);
    assert.strictEqual(cells[1].hidden, true);
    g._hidden.clear();
    g.apply();
    assert.strictEqual(cells[0].colSpan, 4);
    assert.strictEqual(cells[1].hidden, false);
});
test("column chooser toggles columns and persists in localStorage", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g", { storeKey: "t2" });
    w.document.querySelector(".hub-grid-gear").click();
    const boxes = w.document.querySelectorAll(".hub-pop .hub-grid-chooser input[type=checkbox]");
    assert.strictEqual(boxes.length, 4);
    boxes[2].checked = false;
    boxes[2].dispatchEvent(new w.Event("change", { bubbles: true }));
    assert.deepStrictEqual(JSON.parse(w.localStorage.getItem("hub.grid.t2.hidden")), ["name"]);
    assert(g._style.textContent.includes(":nth-child(4)"));
    g.destroy();
    const g2 = w.HubGrid.init("#g", { storeKey: "t2" });
    assert(g2._hidden.has("name"));
});
test("rebind after replacing the table keeps filters and reads new select options", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    g.setFilter("name", "dau");
    g.setFilter("store", "CH02");
    const root = w.document.getElementById("g");
    root.innerHTML = INNER.replace('["CH01","CH02"]', '["CH01","CH02","CH03"]');
    await tick(w, 5);
    assert(root.querySelector("table.hub-grid-table"));
    assert.strictEqual(root.querySelectorAll("tr.hub-grid-filter-row").length, 1);
    const sel = w.document.getElementById(ctlId(g, "store"));
    assert.deepStrictEqual(Array.from(sel.options).map((o) => o.value), ["", "CH01", "CH02", "CH03"]);
    assert.strictEqual(sel.value, "CH02");
    assert.strictEqual(w.document.getElementById(ctlId(g, "name")).value, "dau");
    assert(w.document.getElementById(ctlId(g, "name")).closest("tr.hub-grid-filter-row"));
    assert.deepStrictEqual(visible(w), ["Dầu DO"]);
    assert.strictEqual(g.state.filters.name.value, "dau");
    g.setOptions("store", ["CH09"]);
    assert(Array.from(sel.options).some((o) => o.value === "CH02") && sel.value === "CH02");
});
test("rebind restores focus and selection inside a control", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const inp = w.document.getElementById(ctlId(g, "name"));
    inp.focus();
    inp.value = "dau";
    inp.setSelectionRange(1, 2);
    inp.dispatchEvent(new w.Event("input", { bubbles: true }));
    const root = w.document.getElementById("g");
    root.innerHTML = INNER;
    await tick(w, 5);
    assert.strictEqual(w.document.activeElement, inp);
    assert.strictEqual(inp.selectionStart, 1);
    assert.strictEqual(inp.selectionEnd, 2);
});
test("rows appended later are filtered (client)", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    g.setFilter("name", "dau");
    w.document.querySelector("#g tbody").insertAdjacentHTML("beforeend",
        '<tr><td></td><td data-value="2026-12-06">06/12</td><td>CH01</td><td>Xăng E5</td><td>1</td><td></td></tr>'
        + '<tr><td></td><td data-value="2026-12-06">06/12</td><td>CH01</td><td>Dầu mazut</td><td>1</td><td></td></tr>');
    await tick(w, 60);
    assert.deepStrictEqual(visible(w), ["Dầu DO", "Dầu hỏa", "Dầu mazut"]);
});
test("compact mode moves controls into a panel and back", () => {
    const w = make(TABLE);
    let matches = true;
    const listeners = [];
    w.matchMedia = () => ({ get matches() { return matches; }, addEventListener: (t, f) => listeners.push(f) });
    const g = w.HubGrid.init("#g");
    const panel = w.document.querySelector("#g .hub-grid-panel");
    assert(panel && panel.hidden);
    assert(panel.querySelector("label") && panel.querySelectorAll(".hub-grid-f").length === 4);
    assert.strictEqual(w.document.querySelectorAll("tr.hub-grid-filter-row .hub-grid-f").length, 0);
    g.setFilter("name", "dau");
    assert.strictEqual(w.document.querySelector(".hub-grid-filter-toggle .hub-grid-badge").textContent, "1");
    w.document.querySelector(".hub-grid-filter-toggle").click();
    assert.strictEqual(panel.hidden, false);
    matches = false;
    listeners.forEach((f) => f());
    assert.strictEqual(w.document.querySelector("#g .hub-grid-panel"), null);
    assert.strictEqual(w.document.querySelectorAll("tr.hub-grid-filter-row .hub-grid-f").length, 4);
    assert.strictEqual(w.document.querySelector(".hub-grid-filter-toggle"), null);
});
test("toolbar: author toolbar gets the gear, otherwise one is created first in the root", () => {
    const w = make(TABLE.replace('<div id="g">', '<div id="g"><div data-hub-grid-toolbar><div data-hub-grid-actions><button class="btn">A</button><button class="btn">B</button></div></div>'));
    w.HubGrid.init("#g");
    assert(w.document.querySelector("#g [data-hub-grid-toolbar] .hub-grid-gear"));
    assert.strictEqual(w.document.querySelectorAll("#g [data-hub-grid-actions] > button").length, 2);
    const w2 = make(TABLE);
    w2.HubGrid.init("#g");
    assert(w2.document.querySelector("#g > .hub-grid-toolbar:first-child .hub-grid-gear"));
});
test("destroy cleans up", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    g.setFilter("name", "dau");
    g.destroy();
    assert.strictEqual(w.document.querySelector(".hub-grid-filter-row"), null);
    assert.strictEqual(visible(w).length, 3);
    assert.strictEqual(w.HubGrid.get("#g"), null);
});

// ------------------------------------------------------------------ server mode
test("server mode: setFilter emits params and replaceState keeps unrelated params", () => {
    const w = make(TABLE);
    const calls = [];
    const events = [];
    const g = w.HubGrid.init("#g", {
        mode: "server", urlMode: "query", loading: false, resetParams: ["after", "partial"], fixedParams: { partial: "1" },
        sortParam: "sort", onChange: (st, p, gr) => calls.push([st, p.toString(), gr]),
    });
    w.document.getElementById("g").addEventListener("hubgrid:change", (e) => events.push(e.detail));
    g.setFilter("name", "dau");
    assert.strictEqual(calls.length, 1);
    assert.strictEqual(calls[0][1], "name=dau&partial=1");
    assert.strictEqual(calls[0][2], g);
    assert.strictEqual(events.length, 1);
    assert.strictEqual(events[0].params.get("name"), "dau");
    const u = new w.URL(w.location.href);
    assert.strictEqual(u.searchParams.get("keep"), "1");
    assert.strictEqual(u.searchParams.get("name"), "dau");
    assert.strictEqual(u.searchParams.get("after"), null);
    assert.strictEqual(u.searchParams.get("q"), "old");
    g.setFilter("name", "dau");
    assert.strictEqual(calls.length, 1);
    g.setFilter("amt", "5", { op: "gt" });
    assert.strictEqual(calls.length, 2);
    assert.strictEqual(new w.URL(w.location.href).searchParams.get("amt_op"), null);
    const sortOf = () => new w.URL(w.location.href).searchParams.get("sort");
    w.document.querySelector('#g th[data-key="name"]').click();
    assert.strictEqual(sortOf(), "name");
    w.document.querySelector('#g th[data-key="name"]').click();
    assert.strictEqual(sortOf(), "-name");
    w.document.querySelector('#g th[data-key="name"]').click();
    assert.strictEqual(sortOf(), null);
    assert.strictEqual(w.document.querySelectorAll("#g tbody tr[hidden]").length, 0);
    g.reset();
    const u2 = new w.URL(w.location.href);
    assert.strictEqual(u2.searchParams.get("name"), null);
    assert.strictEqual(u2.searchParams.get("partial"), "1");
    assert.strictEqual(u2.searchParams.get("keep"), "1");
});
test("server mode: initial state from URL, then th data-value; defaultSort", () => {
    const html = TABLE.replace('data-key="store"', 'data-key="store" data-value="CH01"');
    const w = make(html, "http://localhost/x?name=dau&amt=100&amt_op=gt&sort=-amt#frag");
    const calls = [];
    const g = w.HubGrid.init("#g", { mode: "server", urlMode: "query", loading: false, defaultSort: "-date", onChange: (s, p) => calls.push(p.toString()) });
    assert.strictEqual(g.state.filters.name.value, "dau");
    assert.strictEqual(g.state.filters.store.value, "CH01");
    assert.deepStrictEqual(g.state.sort, { key: "amt", dir: "desc" });
    const w2 = make(TABLE, "http://localhost/x");
    const g2 = w2.HubGrid.init("#g", { mode: "server", urlMode: "query", loading: false, defaultSort: "-date", onChange: () => {} });
    assert.deepStrictEqual(g2.state.sort, { key: "date", dir: "desc" });
    assert.strictEqual(g2.params().toString(), "");
    w2.document.querySelector('#g th[data-key="date"]').click();
    assert.deepStrictEqual(g2.state.sort, { key: "date", dir: "asc" });
    assert.strictEqual(g2.params().get("sort"), "date");
    w2.document.querySelector('#g th[data-key="date"]').click();
    assert.strictEqual(g2.params().has("sort"), false);
    g.setFilter("name", "", { silent: true });
    assert.strictEqual(calls.length, 0);
});
test("server mode with data-param-op: op menu offered and sent when not default", () => {
    const html = TABLE.replace('data-key="name"', 'data-key="name" data-param-op="name_op" data-ops="contains,equals"');
    const w = make(html);
    const g = w.HubGrid.init("#g", { mode: "server", url: false });
    w.document.getElementById(ctlId(g, "name")).nextSibling.click();
    const items = w.document.querySelectorAll(".hub-pop .hub-grid-menu-item");
    assert.deepStrictEqual(Array.from(items).map((i) => i.textContent), ["Chứa", "Bằng", "Xóa lọc"]);
    items[1].click();
    g.setFilter("name", "do");
    assert.strictEqual(g.params().get("name_op"), "equals");
    assert.strictEqual(w.location.search.includes("name"), false);
});
test("popover: toggle, Esc closes and refocuses the anchor", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const btn = w.document.getElementById(ctlId(g, "name")).nextSibling;
    btn.focus();
    btn.click();
    assert(w.document.querySelector(".hub-pop"));
    assert(w.HubGrid.anyBusy());
    w.document.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    assert.strictEqual(w.document.querySelector(".hub-pop"), null);
    assert.strictEqual(w.document.activeElement, btn);
});
test("date range popover applies range and presets", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const inp = w.document.getElementById(ctlId(g, "date"));
    inp.click();
    const pop = w.document.querySelector(".hub-pop-dr");
    assert(pop && pop.querySelectorAll(".hub-dr-cal").length === 2);
    assert.strictEqual(pop.querySelectorAll(".hub-dr-day").length, 84);
    assert.strictEqual(pop.querySelector(".hub-dr-wd").textContent, "T2");
    pop.querySelector('[data-preset="today"]').click();
    pop.querySelector('[data-act="ok"]').click();
    assert.strictEqual(w.document.querySelector(".hub-pop"), null);
    const f = g.state.filters.date;
    assert.strictEqual(f.value.length, 10);
    assert.strictEqual(inp.value, w.HubDateRange.format("daterange", f.value, f.value2));
    const seen = [];
    w.HubDateRange.open(inp, { mode: "daterange", from: "2026-12-10", to: "2026-12-20", onApply: (a, b) => seen.push([a, b]) });
    const p2 = w.document.querySelector(".hub-pop-dr");
    p2.querySelector('.hub-dr-cal[data-side="R"] .hub-dr-day[data-d="2026-12-05"]').click();
    p2.querySelector('[data-act="ok"]').click();
    assert.deepStrictEqual(seen, [["2026-12-05", "2026-12-05"]]);
});
test("datetimerange popover has time spinners with wrap-around and defaults", () => {
    const w = make(TABLE);
    const seen = [];
    w.HubDateRange.open(w.document.body, { mode: "datetimerange", onApply: (a, b) => seen.push([a, b]) });
    const p = w.document.querySelector(".hub-pop-dr");
    const ins = p.querySelectorAll(".hub-dr-tin");
    assert.deepStrictEqual(Array.from(ins).map((i) => i.value), ["00", "00", "00", "23", "59", "59"]);
    p.querySelector('[data-spin="L:h:-1"]').click();
    assert.strictEqual(ins[0].value, "23");
    p.querySelector('[data-spin="R:s:1"]').click();
    assert.strictEqual(ins[5].value, "00");
    p.querySelector('.hub-dr-cal[data-side="L"] .hub-dr-day:not(.is-other)').click();
    p.querySelector('.hub-dr-cal[data-side="R"] .hub-dr-day:not(.is-other)').click();
    p.querySelector('[data-act="ok"]').click();
    assert(/T23:00:00$/.test(seen[0][0]) && /T23:59:00$/.test(seen[0][1]));
});
test("date mode applies on day click", () => {
    const w = make(TABLE);
    const seen = [];
    w.HubDateRange.open(w.document.body, { mode: "date", from: "2026-12-05", onApply: (a, b) => seen.push([a, b]) });
    const p = w.document.querySelector(".hub-pop-dr");
    assert.strictEqual(p.querySelectorAll(".hub-dr-cal").length, 1);
    assert.strictEqual(p.querySelector(".hub-dr-month").textContent, "Tháng 12 2026");
    p.querySelector('.hub-dr-day[data-d="2026-12-09"]').click();
    assert.deepStrictEqual(seen, [["2026-12-09", ""]]);
    assert.strictEqual(w.document.querySelector(".hub-pop"), null);
});
test("calendar draws selection only in its own month, panel scrolls when tall", () => {
    const w = make(TABLE);
    w.HubDateRange.open(w.document.body, { mode: "daterange", from: "2026-11-29", to: "2026-12-05", onApply() {} });
    const p = w.document.querySelector(".hub-pop-dr");
    const dec = p.querySelector('.hub-dr-cal[data-side="R"]');
    assert.strictEqual(dec.querySelector(".hub-dr-month").textContent, "Tháng 12 2026");
    assert(dec.querySelector('.hub-dr-day[data-d="2026-12-05"]').classList.contains("is-end"));
    assert(!dec.querySelector('.hub-dr-day[data-d="2026-11-30"]').classList.contains("is-in"));   // other-month day
    const nov = p.querySelector('.hub-dr-cal[data-side="L"]');
    assert(nov.querySelector('.hub-dr-day[data-d="2026-11-29"]').classList.contains("is-start"));
    assert(!nov.querySelector('.hub-dr-day[data-d="2026-12-05"]').classList.contains("is-end"));  // Dec 5 shown in Nov grid
});
// ------------------------------------------------------------------ select filter -> SearchCombobox
const comboCode = fs.readFileSync(require("path").join(require("path").dirname(process.argv[2]), "search-combobox.js"), "utf8");
function makeCombo(html) {
    const dom = new JSDOM(`<!doctype html><html><head></head><body>${html || ""}</body></html>`,
        { url: "http://localhost/list", runScripts: "outside-only" });
    dom.window.eval("window.HubFmt = { stripVN: (s) => String(s).toLowerCase() };");
    dom.window.eval(comboCode);
    dom.window.eval(code);
    return dom.window;
}
test("select filter becomes a combobox: arrow, value kept by the hidden select, (x) resets", () => {
    const w = makeCombo(TABLE);
    const g = w.HubGrid.init("#g");
    const sel = w.document.getElementById(ctlId(g, "store"));
    const input = w.document.getElementById(ctlId(g, "store") + "__cb");
    assert(sel.hidden && input && input.getAttribute("role") === "combobox");
    assert.strictEqual(input.getAttribute("aria-label"), "Cửa hàng");
    const wrap = input.parentNode;
    assert(wrap.querySelector(".sc-toggle") && wrap.querySelector(".sc-clear").hidden);
    g.setFilter("store", "CH01");
    assert.strictEqual(input.value, "CH01");
    assert(!wrap.querySelector(".sc-clear").hidden);
    wrap.querySelector(".sc-clear").click();
    assert(!g.state.filters.store);
    assert.strictEqual(sel.value, "");
});
test("selectCombobox:false and data-select-combobox=false keep the plain select", () => {
    const w = makeCombo(TABLE);
    w.HubGrid.init("#g", { selectCombobox: false });
    assert.strictEqual(w.document.querySelectorAll(".sc-wrap").length, 0);
    const w2 = makeCombo(TABLE.replace('<div id="g">', '<div id="g" data-select-combobox="false">'));
    w2.HubGrid.init("#g");
    assert.strictEqual(w2.document.querySelectorAll(".sc-wrap").length, 0);
});
test("without search-combobox.js the select filter stays a plain select", () => {
    const w = make(TABLE);
    w.HubGrid.init("#g");
    assert.strictEqual(w.document.querySelectorAll(".sc-wrap").length, 0);
});

test("funnel only on text/number; select and date mark activity on the wrapper", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const wrap = (k) => w.document.getElementById(ctlId(g, k)).parentNode;
    assert(wrap("name").querySelector(".hub-grid-fbtn") && wrap("amt").querySelector(".hub-grid-fbtn"));
    assert.strictEqual(wrap("store").querySelector(".hub-grid-fbtn"), null);
    assert.strictEqual(wrap("date").querySelector(".hub-grid-fbtn"), null);
    assert(wrap("store").classList.contains("hub-grid-f-select") && wrap("date").classList.contains("hub-grid-f-daterange"));
    assert(!wrap("store").classList.contains("is-active"));
    g.setFilter("store", "CH01");
    g.setFilter("date", "2026-12-01", { value2: "2026-12-05" });
    assert(wrap("store").classList.contains("is-active") && wrap("date").classList.contains("is-active"));
    g.clear("store");
    assert(!wrap("store").classList.contains("is-active"));
    // the date popover still clears (its own "Xóa")
    w.document.getElementById(ctlId(g, "date")).click();
    w.document.querySelector('.hub-pop-dr [data-act="clear"]').click();
    assert(!wrap("date").classList.contains("is-active"));
    assert.strictEqual(g.state.filters.date, undefined);
});
test("data-hidden columns of a server-mode grid stay hidden after rebind, stored choice wins", async () => {
    const html = TABLE.replace('data-key="amt"', 'data-key="amt" data-hidden');
    const w = make(html);
    const g = w.HubGrid.init("#g", { mode: "server", url: false });
    assert(g._hidden.has("amt"));
    assert(g._style.textContent.includes(":nth-child(5)"));
    w.document.getElementById("g").innerHTML = INNER.replace('data-key="amt"', 'data-key="amt" data-hidden');
    await tick(w, 5);
    assert(g._hidden.has("amt") && g._style.textContent.includes(":nth-child(5)"));
    // a stored choice (even an empty list) replaces data-hidden
    const w2 = make(html);
    w2.localStorage.setItem("hub.grid.s3.hidden", "[]");
    const g2 = w2.HubGrid.init("#g", { mode: "server", url: false, storeKey: "s3" });
    assert.strictEqual(g2._hidden.size, 0);
});
test("thead cells are opaque (css contract for sticky headers)", () => {
    const css = fs.readFileSync(process.argv[2].replace(/hub-grid\.js$/, "hub-grid.css"), "utf8");
    assert(/\.hub-grid-table > thead > tr > th \{[^}]*background-color: var\(--hub-grid-head-bg/.test(css));
    assert(/border-bottom-width: 0/.test(css) && /box-shadow: inset 0 -1px 0/.test(css));
});
// ------------------------------------------------------------------ 1.0: loading state + URL modes
const BASE = "http://localhost/list?keep=1&after=5&q=old";
test("defaults: server mode = hash + loading, client mode = query, no loading; attributes override", () => {
    const w = make(TABLE);
    const gs = w.HubGrid.init("#g", { mode: "server" });
    assert.strictEqual(gs.opts.urlMode, "hash");
    assert.strictEqual(gs.opts.loading, true);
    assert.strictEqual(gs.opts.loadingTimeout, 15000);
    assert.strictEqual(gs.opts.historyPush, false);
    const w2 = make(TABLE);
    const gc = w2.HubGrid.init("#g");
    assert.strictEqual(gc.opts.urlMode, "query");
    assert.strictEqual(gc.opts.loading, false);
    const w3 = make(TABLE.replace('<div id="g">', '<div id="g" data-mode="server" data-url-mode="query" data-loading="false">'));
    const g3 = w3.HubGrid.init("#g");
    assert.strictEqual(g3.opts.urlMode, "query");
    assert.strictEqual(g3.opts.loading, false);
    const w4 = make(TABLE.replace('<div id="g">', '<div id="g" data-mode="server" data-url-mode="bogus" data-history-push>'));
    assert.strictEqual(w4.HubGrid.init("#g").opts.urlMode, "hash");
    assert.strictEqual(w4.HubGrid.get("#g").opts.historyPush, true);
});
test("loading: class + aria-busy on emit, ends when tbody rows are added", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g", { mode: "server" });
    const root = w.document.getElementById("g");
    g.setFilter("name", "dau", { silent: true });
    assert(!root.classList.contains("is-loading"));          // silent: nothing emitted
    g.setFilter("name", "dau2");
    assert(root.classList.contains("is-loading") && root.getAttribute("aria-busy") === "true");
    assert(g.loading() === true);
    assert.strictEqual(w.HubGrid.anyBusy(), false);           // anyBusy stays focus/popover only
    root.querySelector("tbody").innerHTML = '<tr><td></td><td></td><td>CH01</td><td>Mới</td><td>1</td><td></td></tr>';
    await tick(w, 5);
    assert(!root.classList.contains("is-loading") && !root.hasAttribute("aria-busy"));
    assert.strictEqual(g.loading(), false);
});
test("loading: ends when the table is replaced (rebind), manual on/off, static helper, timeout, client no-op", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g", { mode: "server", loadingTimeout: 40 });
    const root = w.document.getElementById("g");
    g.setFilter("name", "a");
    assert(root.classList.contains("is-loading"));
    root.innerHTML = INNER;
    await tick(w, 5);
    assert(!root.classList.contains("is-loading"));
    g.loading(true);
    assert(root.classList.contains("is-loading"));
    g.loading(false);
    assert(!root.classList.contains("is-loading"));
    w.HubGrid.loading(root, true);
    assert(root.classList.contains("is-loading") && w.HubGrid.loading(g) === true);
    w.HubGrid.loading(g, false);
    assert(!root.classList.contains("is-loading"));
    g.loading(true);
    await tick(w, 80);                                         // safety timeout
    assert(!root.classList.contains("is-loading"));
    const wc = make(TABLE);
    const gc = wc.HubGrid.init("#g");
    gc.loading(true);
    gc.setFilter("name", "dau");
    assert(!wc.document.getElementById("g").classList.contains("is-loading"));
    // loading:false in server mode never starts by itself
    const w2 = make(TABLE);
    const g2 = w2.HubGrid.init("#g", { mode: "server", loading: false, urlMode: "query" });
    g2.setFilter("name", "x");
    assert(!w2.document.getElementById("g").classList.contains("is-loading"));
});
test("hash mode: state goes into the hash, query untouched, no hash when empty", () => {
    const w = make(TABLE, BASE);
    const calls = [];
    const g = w.HubGrid.init("#g", { mode: "server", fixedParams: { partial: "1" }, onChange: (s, p) => calls.push(p.toString()) });
    g.setFilter("name", "dau");
    assert.strictEqual(w.location.hash, "#name=dau");
    assert.strictEqual(w.location.search, "?keep=1&after=5&q=old");
    assert.strictEqual(calls[0], "name=dau&partial=1");        // params() keeps fixedParams, the hash does not
    w.document.querySelector('#g th[data-key="amt"]').click();
    assert.strictEqual(w.location.hash, "#name=dau&sort=amt");
    g.reset();
    assert.strictEqual(w.location.hash, "");
    assert.strictEqual(w.location.search, "?keep=1&after=5&q=old");
    const w2 = make(TABLE, BASE);
    const g2 = w2.HubGrid.init("#g", { mode: "server", url: false });
    g2.setFilter("name", "dau");
    assert.strictEqual(w2.location.hash, "");                  // url:false disables URL sync in every mode
});
test("hash mode: initial state read from the hash, one initial change is emitted", async () => {
    const w = make(TABLE, "http://localhost/list?keep=1#name=dau&amt=100&amt_op=gt&sort=-amt");
    const calls = [];
    const events = [];
    w.document.getElementById("g").addEventListener("hubgrid:change", (e) => events.push(e.detail));
    const g = w.HubGrid.init("#g", {
        mode: "server", onChange: (st, p, gr, info) => calls.push([p.toString(), info.initial]),
    });
    assert.strictEqual(g.state.filters.name.value, "dau");
    assert.strictEqual(g.state.filters.amt.value, "100");
    assert.deepStrictEqual(g.state.sort, { key: "amt", dir: "desc" });
    assert.strictEqual(calls.length, 0);                       // emitted after init returns
    await tick(w, 5);
    assert.strictEqual(calls.length, 1);
    assert.strictEqual(calls[0][1], true);
    assert(calls[0][0].includes("name=dau") && calls[0][0].includes("amt=100") && calls[0][0].includes("sort=-amt"));
    assert.strictEqual(events.length, 1);
    assert.strictEqual(events[0].initial, true);
    assert(w.document.getElementById("g").classList.contains("is-loading"));   // app is expected to fetch
    g.setFilter("name", "zz");
    assert.strictEqual(events[1].initial, false);
});
test("hash mode: empty state emits nothing; unrelated hash counts as empty", async () => {
    const w = make(TABLE, "http://localhost/list?keep=1#tab-a");
    const calls = [];
    w.HubGrid.init("#g", { mode: "server", onChange: (s, p) => calls.push(p.toString()) });
    await tick(w, 5);
    assert.strictEqual(calls.length, 0);
    assert.strictEqual(w.location.hash, "#tab-a");
});
test("hash mode: old query links fall back, are moved into the hash and emit initially", async () => {
    const w = make(TABLE, "http://localhost/list?keep=1&name=dau&sort=-amt&after=3");
    const calls = [];
    const g = w.HubGrid.init("#g", { mode: "server", resetParams: ["after"], onChange: (s, p, gr, info) => calls.push([p.toString(), info.initial]) });
    assert.strictEqual(g.state.filters.name.value, "dau");
    assert.deepStrictEqual(g.state.sort, { key: "amt", dir: "desc" });
    assert.strictEqual(w.location.search, "?keep=1&after=3");  // managed params left the query, others stay
    assert.strictEqual(w.location.hash, "#name=dau&sort=-amt");
    await tick(w, 5);
    assert.strictEqual(calls.length, 1);
    assert.strictEqual(calls[0][1], true);
});
test("hash mode + historyPush: pushes entries, back/hashchange re-reads state and emits", async () => {
    const w = make(TABLE, BASE);
    const calls = [];
    const g = w.HubGrid.init("#g", { mode: "server", historyPush: true, loading: false, onChange: (s, p) => calls.push(p.toString()) });
    const len = w.history.length;
    g.setFilter("name", "dau");
    assert.strictEqual(w.history.length, len + 1);
    assert.strictEqual(w.location.hash, "#name=dau");
    w.location.hash = "name=zz&sort=-amt";                     // like the back button: hashchange fires
    await tick(w, 20);
    assert.strictEqual(g.state.filters.name.value, "zz");
    assert.deepStrictEqual(g.state.sort, { key: "amt", dir: "desc" });
    assert.strictEqual(w.document.getElementById(ctlId(g, "name")).value, "zz");
    assert.strictEqual(calls[calls.length - 1], "name=zz&sort=-amt");
    let writes = 0;
    ["pushState", "replaceState"].forEach((k) => { const o = w.history[k].bind(w.history); w.history[k] = (...a) => { writes++; return o(...a); }; });
    w.location.hash = "";
    await tick(w, 20);
    assert.deepStrictEqual(g.state, { filters: {}, sort: null });
    assert.strictEqual(writes, 0);                             // re-reading never writes the URL again
    g.destroy();
    w.location.hash = "name=late";
    await tick(w, 20);
    assert.strictEqual(calls[calls.length - 1], "");           // destroyed: listener removed
});
test("reload mode: navigates to the URL with the new query, keeps loading until unload", () => {
    const w = make(TABLE, BASE + "#frag");
    const seen = [];
    w.HubGrid._navigate = (u) => seen.push(String(u));
    const g = w.HubGrid.init("#g", { mode: "server", urlMode: "reload", resetParams: ["after"] });
    g.setFilter("name", "dau");
    assert.deepStrictEqual(seen, ["http://localhost/list?keep=1&q=old&name=dau#frag"]);
    assert.strictEqual(w.location.search, "?keep=1&after=5&q=old");   // no replaceState: the page reloads instead
    assert(w.document.getElementById("g").classList.contains("is-loading"));
    const w2 = make(TABLE, BASE);
    const s2 = [];
    w2.HubGrid._navigate = (u) => s2.push(u);
    const g2 = w2.HubGrid.init("#g", { mode: "server", urlMode: "reload", url: false });
    g2.setFilter("name", "dau");
    assert.strictEqual(s2.length, 0);
    // initial state of a reload-mode grid comes from the query string, no initial emit
    const w3 = make(TABLE, "http://localhost/x?name=dau");
    const c3 = [];
    const g3 = w3.HubGrid.init("#g", { mode: "server", urlMode: "reload", onChange: () => c3.push(1) });
    assert.strictEqual(g3.state.filters.name.value, "dau");
    assert.strictEqual(c3.length, 0);
});
test("query mode (0.5 behaviour) still replaces the query string and never touches the hash", () => {
    const w = make(TABLE, BASE + "#keep");
    const g = w.HubGrid.init("#g", { mode: "server", urlMode: "query", loading: false });
    g.setFilter("name", "dau");
    assert.strictEqual(w.location.search, "?keep=1&after=5&q=old&name=dau");
    assert.strictEqual(w.location.hash, "#keep");
    assert(!w.document.getElementById("g").classList.contains("is-loading"));
});
// ------------------------------------------------------------------ 1.0: reset-all-filters button
test("reset button sits in the rownum filter cell, is dim at default and highlighted when state differs", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const btn = w.document.querySelector("tr.hub-grid-filter-row th:first-child .hub-grid-reset");
    assert(btn, "in the rownum cell");
    assert(btn.querySelector("svg") && btn.textContent === "");     // icon only
    assert.strictEqual(btn.title, "Chưa có bộ lọc nào");             // nothing to reset
    assert.strictEqual(btn.getAttribute("aria-label"), "Chưa có bộ lọc nào");
    assert.strictEqual(btn.disabled, true);
    assert(!btn.classList.contains("is-active"));
    g.setFilter("name", "dau");
    assert.strictEqual(btn.disabled, false);
    assert(btn.classList.contains("is-active"));
    assert.strictEqual(btn.title, "Xóa tất cả bộ lọc");
    assert.strictEqual(btn.getAttribute("aria-label"), "Xóa tất cả bộ lọc");
    g.clear("name");
    assert.strictEqual(btn.disabled, true);
    w.document.querySelector('#g th[data-key="name"]').click();     // a sort alone also counts
    assert.strictEqual(btn.disabled, false);
    // survives a rebind
    w.document.getElementById("g").innerHTML = INNER;
    return tick(w, 5).then(() => {
        const b2 = w.document.querySelectorAll("tr.hub-grid-filter-row .hub-grid-reset");
        assert.strictEqual(b2.length, 1);
        assert(b2[0].closest("th") === w.document.querySelector("tr.hub-grid-filter-row th:first-child"));
    });
});
test("reset button click resets filters and sort, keeps fixedParams, emits exactly once", () => {
    const w = make(TABLE, BASE);
    const calls = [];
    const g = w.HubGrid.init("#g", { mode: "server", urlMode: "query", loading: false, defaultSort: "-date",
        fixedParams: { partial: "1" }, onChange: (s, p) => calls.push(p.toString()) });
    g.setFilter("name", "dau");
    g.setFilter("store", "CH01");
    w.document.querySelector('#g th[data-key="amt"]').click();
    calls.length = 0;
    const btn = w.document.querySelector(".hub-grid-reset");
    assert.strictEqual(btn.disabled, false);
    btn.click();
    assert.deepStrictEqual(calls, ["partial=1"]);
    assert.deepStrictEqual(g.state, { filters: {}, sort: { key: "date", dir: "desc" } });
    assert.strictEqual(btn.disabled, true);
    assert.strictEqual(w.document.getElementById(ctlId(g, "name")).value, "");
    btn.click();                                                   // disabled: nothing more
    assert.strictEqual(calls.length, 1);
});
test("reset restores th data-value defaults; the button is dim while the state equals them", () => {
    const html = TABLE.replace('data-key="store"', 'data-key="store" data-value="CH01"');
    const w = make(html);
    const g = w.HubGrid.init("#g");
    const btn = w.document.querySelector(".hub-grid-reset");
    assert.strictEqual(g.state.filters.store.value, "CH01");
    assert.strictEqual(btn.disabled, true);
    g.setFilter("store", "CH02");
    assert.strictEqual(btn.disabled, false);
    btn.click();
    assert.strictEqual(g.state.filters.store.value, "CH01");
    assert.strictEqual(btn.disabled, true);
    g.clear("store");                                              // cleared by the user: differs from the default
    assert.strictEqual(btn.disabled, false);
});
test("reset button fallback: first filter cell without a control, else the toolbar", () => {
    const noRownum = INNER.replace('<th data-rownum>#</th>', '<th><input type="checkbox"></th>');
    const w = make(`<div id="g">${noRownum}</div>`);
    w.HubGrid.init("#g");
    assert(w.document.querySelector("tr.hub-grid-filter-row th:first-child .hub-grid-reset"));
    const allFilter = `<div id="g"><table><thead><tr><th data-key="a" data-filter="text">A</th><th data-key="b" data-filter="select" data-options='["x"]'>B</th></tr></thead><tbody><tr><td>1</td><td>x</td></tr></tbody></table></div>`;
    const w2 = make(allFilter);
    w2.HubGrid.init("#g");
    assert.strictEqual(w2.document.querySelectorAll(".hub-grid-reset").length, 1);
    assert(w2.document.querySelector(".hub-grid-toolbar .hub-grid-tools .hub-grid-reset"));
    assert.strictEqual(w2.document.querySelector("tr.hub-grid-filter-row .hub-grid-reset"), null);
});
test("resetButton:false and data-reset-button=false hide it", () => {
    const w = make(TABLE);
    w.HubGrid.init("#g", { resetButton: false });
    assert.strictEqual(w.document.querySelector(".hub-grid-reset"), null);
    const w2 = make(TABLE.replace('<div id="g">', '<div id="g" data-reset-button="false">'));
    w2.HubGrid.init("#g");
    assert.strictEqual(w2.document.querySelector(".hub-grid-reset"), null);
    assert.strictEqual(w2.document.querySelector(".hub-grid-panel-reset"), null);
});
test("compact panel has the same icon-only reset button at the top", () => {
    const w = make(TABLE);
    w.matchMedia = () => ({ matches: true, addEventListener() {} });
    const g = w.HubGrid.init("#g");
    const panel = w.document.querySelector("#g .hub-grid-panel");
    const btn = panel.firstElementChild;
    assert(btn.classList.contains("hub-grid-reset") && btn.classList.contains("hub-grid-panel-reset"));
    assert(btn.textContent === "" && btn.querySelector("svg"));
    assert.strictEqual(btn.disabled, true);
    assert.strictEqual(btn.title, "Chưa có bộ lọc nào");
    g.setFilter("name", "dau");
    assert.strictEqual(btn.disabled, false);
    assert.strictEqual(btn.title, "Xóa tất cả bộ lọc");
    assert.strictEqual(btn.getAttribute("aria-label"), "Xóa tất cả bộ lọc");
    btn.click();
    assert.deepStrictEqual(g.state, { filters: {}, sort: null });
    assert.strictEqual(w.document.querySelector(".hub-grid-toolbar .hub-grid-reset"), null);
});
test("uses HubFmt.stripVN when present", () => {
    const w = make();
    w.HubFmt = { stripVN: (s) => "X" + String(s).toLowerCase(), escapeHtml: (s) => s };
    assert.strictEqual(w.HubGrid.match("text", "contains", "abc", { value: "abc" }), true);
    assert.strictEqual(w.HubGrid.match("text", "equals", "abc", { value: "abc" }), true);
});
test("text/number filters have an (x) inside that clears the column; hidden while empty", async () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const inp = w.document.getElementById(ctlId(g, "name"));
    const x = inp.parentNode.querySelector(".hub-grid-fclear");
    assert(x && x.hidden, "x exists and is hidden while empty");
    assert(w.document.getElementById(ctlId(g, "amt")).parentNode.querySelector(".hub-grid-fclear"));
    assert.strictEqual(w.document.getElementById(ctlId(g, "store")).parentNode.querySelector(".hub-grid-fclear"), null);
    inp.value = "dầu";
    inp.dispatchEvent(new w.Event("input"));
    assert(!x.hidden, "x shows while typing");
    await tick(w, 450);
    assert.strictEqual(g.state.filters.name.value, "dầu");
    x.click();
    assert.strictEqual(inp.value, "");
    assert(x.hidden);
    assert.strictEqual(g.state.filters.name, undefined);
    g.setFilter("name", "xăng");
    assert(!x.hidden, "x follows a programmatic filter");
});
test("client mode keeps the funnel (operators); server mode without data-param-op hides it", () => {
    const w = make(TABLE);
    const g = w.HubGrid.init("#g");
    const fb = (win, gg) => win.document.getElementById(ctlId(gg, "name")).parentNode.querySelector(".hub-grid-fbtn");
    assert(!fb(w, g).hidden);
    assert(fb(w, g).parentNode.classList.contains("has-fbtn"));
    const w2 = make(TABLE.replace('<div id="g">', '<div id="g" data-mode="server" data-url-mode="query" data-loading="false">'));
    const g2 = w2.HubGrid.init("#g");
    assert(fb(w2, g2).hidden, "funnel with only Xóa lọc is hidden");
    const w3 = make(TABLE.replace('<div id="g">', '<div id="g" data-mode="server" data-url-mode="query" data-loading="false">')
        .replace('data-key="name" data-filter="text"', 'data-key="name" data-filter="text" data-param-op="name_op"'));
    const g3 = w3.HubGrid.init("#g");
    assert(!fb(w3, g3).hidden, "data-param-op gives the funnel operators");
});
test("clearButton:false keeps the 1.1 controls (funnel always, no x)", () => {
    const w = make(TABLE.replace('<div id="g">', '<div id="g" data-mode="server" data-clear-button="false" data-url-mode="query" data-loading="false">'));
    const g = w.HubGrid.init("#g");
    const wrap = w.document.getElementById(ctlId(g, "name")).parentNode;
    assert.strictEqual(wrap.querySelector(".hub-grid-fclear"), null);
    assert(!wrap.querySelector(".hub-grid-fbtn").hidden);
});
test("combobox works without HubFmt or an icon font: SVG icons, own classes, no-accent search", async () => {
    const dom = new JSDOM(`<!doctype html><html><body><select id="s" data-combobox><option value="">-- Kho --</option>`
        + `<option value="1">Kho Đông</option><option value="2">Kho Tây</option></select></body></html>`,
        { url: "http://localhost/f", runScripts: "outside-only" });
    const w = dom.window;
    w.eval(comboCode);
    w.SearchCombobox.enhance(w.document.getElementById("s"));
    const wrap = w.document.querySelector(".sc-wrap");
    const input = wrap.querySelector("input");
    assert(input.classList.contains("sc-input"));
    assert(wrap.querySelector(".sc-toggle svg") && wrap.querySelector(".sc-clear svg"));
    assert.strictEqual(w.document.querySelector(".bi"), null);
    assert.strictEqual(w.SearchCombobox.stripVN("Kho Đông"), "kho dong");
    input.focus();
    input.value = "dong";
    input.dispatchEvent(new w.Event("input"));
    await tick(w, 200);
    const items = w.document.querySelectorAll(".sc-dropdown .sc-item");
    assert.strictEqual(items.length, 1);
    assert(items[0].textContent.includes("Kho Đông"));
});
test("combobox shows labels, sub text and typed text as text, never as HTML", async () => {
    const w = make(`<select id="s" data-create><option value="">--</option><option value="1">&lt;img src=x&gt;</option></select><input id="i">`);
    w.eval(fs.readFileSync(require("path").join(require("path").dirname(process.argv[2]), "search-combobox.js"), "utf8"));
    w.SearchCombobox.enhance(w.document.getElementById("s"));
    const input = w.document.querySelector(".sc-input");
    const rows = () => Array.from(w.document.querySelectorAll(".sc-dropdown .sc-item"));
    input.focus();
    await tick(w, 50);
    assert.strictEqual(rows()[0].textContent, "<img src=x>");
    input.value = "<b>moi</b>";
    input.dispatchEvent(new w.Event("input"));
    await tick(w, 200);
    assert(rows()[0].classList.contains("is-create") && rows()[0].textContent.includes("<b>moi</b>"));
    assert.strictEqual(w.document.querySelector(".sc-dropdown img, .sc-dropdown b"), null);
    input.blur();
    const other = w.document.getElementById("i");
    w.SearchCombobox.attach(other, { localItems: () => [{ value: "1", label: "A & B", sub: "<i>x</i>" }] });
    other.focus();
    await tick(w, 50);
    const sub = w.document.querySelector(".sc-dropdown .sc-sub");
    assert.strictEqual(sub.textContent, "<i>x</i>");
    assert.strictEqual(sub.children.length, 0);
    assert.strictEqual(sub.parentNode.firstChild.textContent, "A & B");
});
test("compact panel hides the field of the hidden column, not its neighbour or the reset button", () => {
    for (const resetButton of [true, false]) {
        const w = make(TABLE.replace('data-key="store"', 'data-key="store" data-hidden'));
        w.matchMedia = () => ({ matches: true, addEventListener() {} });
        const g = w.HubGrid.init("#g", { resetButton });
        const hidden = () => Array.from(w.document.querySelectorAll("#g .hub-grid-panel > *"))
            .filter((e) => e.hidden).map((e) => e.querySelector(".hub-grid-pl").textContent);
        assert.deepStrictEqual(hidden(), ["Cửa hàng"]);
        g._applyHidden();
        assert.deepStrictEqual(hidden(), ["Cửa hàng"]);
    }
});
test("HubTable num sort: data-value is a machine number, cell text is Vietnamese", () => {
    const row = (id, attr, text) => `<tr id="${id}"><td${attr}>${text}</td></tr>`;
    const table = (rows) => `<div data-hub-table data-fit="off"><table><thead><tr><th data-sort="num">n</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    const order = (rows) => {
        const w = make(table(rows));
        w.eval(fs.readFileSync(require("path").join(require("path").dirname(process.argv[2]), "hub-ui.js"), "utf8"));
        w.HubTable.init(w.document.querySelector("[data-hub-table]"));
        w.document.querySelector("th").click();
        return Array.from(w.document.querySelectorAll("tbody tr")).map((r) => r.id);
    };
    assert.deepStrictEqual(order(row("a", ' data-value="32.5"', "32,5") + row("b", ' data-value="100"', "100")
        + row("c", ' data-value="4.25"', "4,25")), ["c", "a", "b"]);
    assert.deepStrictEqual(order(row("a", "", "1.250.000") + row("b", "", "98.000,5") + row("c", "", "-340.500")),
        ["c", "b", "a"]);
    // data-value that is not a machine number keeps the Vietnamese reading
    assert.deepStrictEqual(order(row("a", ' data-value="1.234.567"', "x") + row("b", ' data-value="98,5"', "x")
        + row("c", ' data-value="1000"', "x")), ["b", "c", "a"]);
});
test("number text is Vietnamese: dot-grouped integers are thousands, other dots are decimals", () => {
    const { HubGrid } = make();
    const p = HubGrid.parseNumber;
    assert.deepStrictEqual(["250.000", "-1.234.567", "1.234,5", "3.000 ₫", "1.234", "32.5", "0.125", "-0.500", "1234.567", "1.23"].map(p),
        [250000, -1234567, 1234.5, 3000, 1234, 32.5, 0.125, -0.5, 1234.567, 1.23]);
    assert(HubGrid.match("number", "eq", "250.000", { value: "250000" }));
    assert(HubGrid.match("number", "eq", "250000", { value: "250.000" }));
});
test("number parser reads back every formatted output of number_format_cases.json", () => {
    const { HubGrid } = make();
    const file = require("path").join(__dirname, "number_format_cases.json");
    JSON.parse(fs.readFileSync(file, "utf8")).cases.forEach((c) => {
        [c.number, c.vnd, c.decimal].filter((t) => t !== "").forEach((t) => assert.strictEqual(
            HubGrid.parseNumber(t), Number(t.replace(/\./g, "").replace(",", ".")), t));
    });
});
const NUMS = (rows, attr) => `<div id="g"><table><thead><tr><th data-key="n" data-filter="number" data-sort="num"${attr || ""}>N</th></tr></thead>
 <tbody>${rows.map(([id, dv, text]) => `<tr id="${id}"><td${dv == null ? "" : ` data-value="${dv}"`}>${text}</td></tr>`).join("")}</tbody></table></div>`;
const ids = (w) => Array.from(w.document.querySelectorAll("#g tbody tr:not(.hub-grid-norows)")).filter((r) => !r.hidden).map((r) => r.id);
test("client sort and filter: cell text is Vietnamese, cell data-value is a machine number", () => {
    const w = make(NUMS([["a", null, "250.000"], ["b", null, "3.000"], ["c", "1.234", "x"], ["d", null, "32.5"]]));
    const g = w.HubGrid.init("#g");
    w.document.querySelector("th.hub-grid-sortable").click();
    assert.deepStrictEqual(ids(w), ["c", "d", "b", "a"]);
    g.setFilter("n", "1000", { op: "gt" });
    assert.deepStrictEqual(ids(w), ["b", "a"]);
});
test("typed filter is Vietnamese: params and state carry the machine number, the box keeps the text", () => {
    const w = make(NUMS([["a", null, "250.000"], ["b", null, "250"]]), "http://localhost/list");
    const g = w.HubGrid.init("#g");
    const inp = w.document.getElementById(ctlId(g, "n"));
    inp.value = "250.000";
    inp.dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    assert.deepStrictEqual(ids(w), ["a"]);
    assert.strictEqual(inp.value, "250.000");
    assert.strictEqual(g.params().get("n"), "250000");
    assert.strictEqual(g.state.filters.n.value, "250000");
    g.setFilter("n", g.state.filters.n.value);
    assert.deepStrictEqual(ids(w), ["a"]);
});
test("machine filter values (setFilter, th data-value, URL) keep Number() semantics and round-trip", () => {
    const rows = [["a", null, "1,234"], ["b", null, "1.234"]];
    const w = make(NUMS(rows), "http://localhost/list");
    const g = w.HubGrid.init("#g");
    for (const v of ["1.234", 1.234]) {
        g.setFilter("n", v);
        assert.deepStrictEqual(ids(w), ["a"]);
        assert.strictEqual(g.params().get("n"), "1.234");
        assert.strictEqual(w.document.getElementById(ctlId(g, "n")).value, "1,234");
    }
    g.setFilter("n", g.state.filters.n.value);
    assert.deepStrictEqual(ids(w), ["a"]);
    const d = make(NUMS(rows, ' data-value="1.234"'), "http://localhost/list");
    const gd = d.HubGrid.init("#g");
    assert.deepStrictEqual(ids(d), ["a"]);
    gd.clear("n");
    gd.reset();
    assert.deepStrictEqual(ids(d), ["a"]);
    for (const url of ["http://localhost/list?n=1.234", "http://localhost/list#n=1.234"]) {
        const s = make(NUMS(rows), url);
        const gs = s.HubGrid.init("#g", { mode: "server" });
        assert.strictEqual(gs.params().get("n"), "1.234");
        assert.strictEqual(s.document.getElementById(ctlId(gs, "n")).value, "1,234");
    }
});
test("works with require() and no window", () => {
    const m = { exports: {} };
    new Function("module", code)(m);
    assert(m.exports.HubGrid && m.exports.HubDateRange);
    assert.strictEqual(m.exports.HubGrid.match("text", "contains", "Dầu", { value: "dau" }), true);
    assert.strictEqual(m.exports.HubDateRange.parse("05/12/2026"), "2026-12-05");
});

(async () => {
    for (const [name, fn] of tests) {
        try { await fn(); results.push({ name, ok: true }); }
        catch (e) { results.push({ name, ok: false, err: String((e && e.stack) || e) }); }
    }
    process.stdout.write(JSON.stringify(results), () => process.exit(0));   // jsdom timers (loading timeout) must not keep node alive
})();
