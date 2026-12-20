// jsdom tests for hub-select.js. Usage: node run_select.js <hub-select.js> <hub-grid.js>   (NODE_PATH reaches jsdom)
// Prints a JSON array [{name, ok, err}]; test_select_js.py turns each entry into a pytest case.
const fs = require("fs");
const assert0 = require("assert");
const plain = (x) => JSON.parse(JSON.stringify(x === undefined ? null : x));
const assert = Object.assign((...a) => assert0(...a), assert0, {
    deepStrictEqual: (a, b, m) => assert0.deepStrictEqual(plain(a), plain(b), m),
});
const { JSDOM } = require("jsdom");
const selCode = fs.readFileSync(process.argv[2], "utf8");
const gridCode = fs.readFileSync(process.argv[3], "utf8");

const GRID = { mode: "server", url: false, loading: false };
const results = [];
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const tick = (w, ms) => new Promise((r) => w.setTimeout(r, ms || 0));

function rows(vals, extra) {
    return vals.map((v) => `<tr><td><input type="checkbox" class="rc" value="${v}"${(extra && extra[v]) || ""}></td><td>n${v}</td></tr>`).join("");
}
function page(attrs, vals, extra, outer) {
    return `<div id="g" ${outer || ""}>
  <div id="bar" hidden><span id="cnt"></span></div>
  <table id="t" data-hub-select="input.rc" data-hub-select-bar="#bar" data-hub-select-count="#cnt" ${attrs || ""}>
   <thead><tr><th data-hub-select-all></th><th data-key="name" data-filter="text">Tên</th></tr></thead>
   <tbody id="tb">${rows(vals, extra)}</tbody></table></div>`;
}
async function make(html, opts) {
    const dom = new JSDOM(`<!doctype html><html><body>${html}</body></html>`,
        { url: "http://localhost/list?keep=1", runScripts: "outside-only" });
    const w = dom.window;
    if (opts && opts.grid) { w.eval(gridCode); w.HubGrid.init("#g", opts.grid); }
    w.eval(selCode);
    await tick(w, 5);   // DOMContentLoaded: the module boots
    return w;
}
const $ = (w, s) => w.document.querySelector(s);
const head = (w) => $(w, "#t thead input[type=checkbox]");
const click = (w, el) => el.click();
const rowcb = (w, v) => $(w, `#t input.rc[value="${v}"]`);
const listen = (w, name) => { const out = []; w.document.addEventListener(name, (e) => out.push(e.detail)); return out; };
const addRows = (w, vals) => $(w, "#tb").insertAdjacentHTML("beforeend", rows(vals));

test("header checkbox is injected and select all / none toggles every enabled row", async () => {
    const w = await make(page("", [1, 2, 3]));
    assert(head(w), "header checkbox");
    click(w, head(w));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2", "3"]);
    assert.strictEqual(head(w).checked, true);
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 3");
    assert.strictEqual($(w, "#bar").hidden, false);
    click(w, head(w));
    assert.deepStrictEqual(w.HubSelect.get("#t"), []);
    assert.strictEqual($(w, "#bar").hidden, true);
    assert.strictEqual($(w, "#bar").style.display, "none");
});
test("indeterminate while some rows are ticked; a click on it selects everything", async () => {
    const w = await make(page("", [1, 2, 3]));
    click(w, rowcb(w, 1));
    assert.strictEqual(head(w).indeterminate, true);
    assert.strictEqual(head(w).checked, false);
    click(w, head(w));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2", "3"]);
    assert.strictEqual(head(w).indeterminate, false);
    click(w, rowcb(w, 2));
    assert.strictEqual(head(w).indeterminate, true);
});
test("disabled and hidden rows are skipped by select all", async () => {
    const w = await make(page("", [1, 2, 3, 4], { 2: " disabled" }));
    rowcb(w, 4).closest("tr").hidden = true;
    click(w, head(w));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "3"]);
    assert.strictEqual(head(w).checked, true);
});
test("header is disabled when no row can be selected", async () => {
    const w = await make(page("", [1], { 1: " disabled" }));
    assert.strictEqual(head(w).disabled, true);
});
test("scope visible: rows loaded later are not selected and the header goes indeterminate", async () => {
    const w = await make(page("", [1, 2]));
    click(w, head(w));
    addRows(w, [3, 4]);
    await tick(w);
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2"]);
    assert.strictEqual(head(w).indeterminate, true);
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 2");
});
test("scope visible: a replaced tbody drops the selection", async () => {
    const w = await make(page("", [1, 2]));
    click(w, head(w));
    $(w, "#tb").innerHTML = rows([7, 8]);
    await tick(w);
    assert.deepStrictEqual(w.HubSelect.get("#t"), []);
    assert.strictEqual($(w, "#bar").hidden, true);
    assert.strictEqual(head(w).checked, false);
});
test("external [data-hub-select-all][data-hub-select-for] drives the same table", async () => {
    const w = await make(page("", [1, 2]) + '<div id="card" data-hub-select-all data-hub-select-for="#t"></div>');
    w.HubSelect.init(w.document);
    const ext = $(w, "#card input[type=checkbox]");
    assert(ext, "checkbox put into the external element");
    click(w, ext);
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2"]);
    assert.strictEqual(head(w).checked, true);
    click(w, rowcb(w, 1));
    assert.strictEqual(ext.indeterminate, true);
});
test("change event, get/clear by element or selector", async () => {
    const w = await make(page("", [1, 2]));
    const ev = listen(w, "hub-select:change");
    click(w, rowcb(w, 2));
    assert.deepStrictEqual(ev[ev.length - 1], { count: 1, values: ["2"], scope: "visible" });
    assert.deepStrictEqual(w.HubSelect.get($(w, "#t")), ["2"]);
    w.HubSelect.clear("#t");
    assert.deepStrictEqual(ev[ev.length - 1], { count: 0, values: [], scope: "visible" });
    assert.strictEqual(rowcb(w, 2).checked, false);
    assert.deepStrictEqual(w.HubSelect.get("#nothing"), []);
});
test("no change event on first paint", async () => {
    const w = await make(page("", [1]));
    const ev = listen(w, "hub-select:change");
    w.HubSelect.init(w.document);
    await tick(w);
    assert.strictEqual(ev.length, 0);
});
test("init() picks up a table added later (observer) and a fragment (manual init)", async () => {
    const w = await make(page("", [1]));
    w.document.body.insertAdjacentHTML("beforeend",
        '<table id="t2" data-hub-select="input.rc"><thead><tr><th data-hub-select-all></th></tr></thead><tbody>'
        + rows([9]) + "</tbody></table>");
    await tick(w);
    assert($(w, "#t2 thead input[type=checkbox]"), "observer initialised the new table");
});

// ---------------------------------------------------------------- scope filter
const FILTER = 'data-hub-select-scope="filter" data-hub-select-ids-url="/api/ids?x=1"';
function fetchMock(w, answer) {
    const calls = [];
    w.fetch = (url, init) => {
        calls.push(String(url));
        const a = typeof answer === "function" ? answer(url) : answer;
        return a instanceof Error ? Promise.reject(a)
            : Promise.resolve({ ok: a.status == null, status: a.status || 200, json: () => Promise.resolve(a.body) });
    };
    return calls;
}
test("scope filter: select all fetches the ids, selects unloaded rows and ticks rows loaded later", async () => {
    const w = await make(page(FILTER, [1, 2]));
    const calls = fetchMock(w, { body: { ids: [1, 2, 3, 4], total: 4, extra: "ignored" } });
    click(w, head(w));
    assert.strictEqual(head(w).disabled, true, "busy while fetching");
    await tick(w);
    assert.strictEqual(calls.length, 1);
    assert(calls[0].startsWith("http://localhost/api/ids?x=1"), calls[0]);
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2", "3", "4"]);
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 4 (theo bộ lọc)");
    assert.strictEqual(head(w).checked, true);
    addRows(w, [3, 4]);
    await tick(w);
    assert.strictEqual(rowcb(w, 3).checked, true);
    assert.strictEqual(rowcb(w, 4).checked, true);
    assert.strictEqual(head(w).checked, true);
    assert.strictEqual(head(w).disabled, false);
});
test("scope filter: unticking a row removes it from the Set; unticking all clears the Set", async () => {
    const w = await make(page(FILTER, [1, 2]));
    fetchMock(w, { body: { ids: ["1", "2", "3"], total: 3 } });
    click(w, head(w)); await tick(w);
    click(w, rowcb(w, 1));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["2", "3"]);
    assert.strictEqual(head(w).indeterminate, true);
    click(w, head(w));                         // indeterminate -> select all again
    await tick(w);
    assert.deepStrictEqual(w.HubSelect.get("#t").sort(), ["1", "2", "3"]);
    click(w, head(w));                         // all -> none, also the unloaded id "3"
    assert.deepStrictEqual(w.HubSelect.get("#t"), []);
    assert.strictEqual($(w, "#bar").hidden, true);
});
test("scope filter: fetch error leaves the selection unchanged and emits hub-select:error", async () => {
    const w = await make(page(FILTER, [1, 2]));
    click(w, rowcb(w, 1));
    fetchMock(w, new Error("boom"));
    const errs = listen(w, "hub-select:error");
    click(w, head(w)); await tick(w);
    assert.strictEqual(errs.length, 1);
    assert(String(errs[0].error).includes("boom"));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1"]);
    assert.strictEqual(head(w).disabled, false);
    fetchMock(w, { status: 500 });
    click(w, head(w)); await tick(w);
    assert.strictEqual(errs.length, 2);
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1"]);
});
test("scope filter: ids request carries the HubGrid params (filters + fixedParams)", async () => {
    const w = await make(page(FILTER, [1], null, "data-hub-grid"),
        { grid: Object.assign({ fixedParams: { partial: "1" } }, GRID) });
    const g = w.HubGrid.get("#g");
    const calls = fetchMock(w, { body: { ids: [1], total: 1 } });
    g.setFilter("name", "dau");
    await tick(w);
    click(w, head(w)); await tick(w);
    const u = new w.URL(calls[0]);
    assert.strictEqual(u.searchParams.get("name"), "dau");
    assert.strictEqual(u.searchParams.get("partial"), "1");
    assert.strictEqual(u.searchParams.get("x"), "1");
});
test("a filter change clears the selection (both scopes); the initial emit does not", async () => {
    const w = await make(page(FILTER, [1, 2], null, "data-hub-grid"), { grid: GRID });
    const g = w.HubGrid.get("#g");
    fetchMock(w, { body: { ids: [1, 2, 5], total: 3 } });
    click(w, head(w)); await tick(w);
    assert.strictEqual(w.HubSelect.get("#t").length, 3);
    $(w, "#g").dispatchEvent(new w.CustomEvent("hubgrid:change", { detail: { initial: true }, bubbles: true }));
    assert.strictEqual(w.HubSelect.get("#t").length, 3);
    g.setFilter("name", "x");
    await tick(w);
    assert.deepStrictEqual(w.HubSelect.get("#t"), []);
    assert.strictEqual(rowcb(w, 1).checked, false);
    // visible scope too
    const v = await make(page("", [1, 2], null, "data-hub-grid"), { grid: GRID });
    const gv = v.HubGrid.get("#g");
    click(v, head(v));
    assert.strictEqual(v.HubSelect.get("#t").length, 2);
    gv.setFilter("name", "y");
    await tick(v);
    assert.deepStrictEqual(v.HubSelect.get("#t"), []);
});
test("a late ids answer after a filter change is ignored", async () => {
    const w = await make(page(FILTER, [1], null, "data-hub-grid"), { grid: GRID });
    const g = w.HubGrid.get("#g");
    let release;
    w.fetch = () => new Promise((res) => { release = () => res({ ok: true, json: () => Promise.resolve({ ids: [1, 2], total: 2 }) }); });
    click(w, head(w));
    g.setFilter("name", "z");
    await tick(w);
    release(); await tick(w);
    assert.deepStrictEqual(w.HubSelect.get("#t"), []);
    assert.strictEqual(head(w).disabled, false);
});
test("scope filter without an ids url selects the loaded rows into the Set", async () => {
    const w = await make(page('data-hub-select-scope="filter"', [1, 2]));
    click(w, head(w));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2"]);
    addRows(w, [3]); await tick(w);
    assert.strictEqual(rowcb(w, 3).checked, false);
    assert.strictEqual(head(w).indeterminate, true);
});
// ---------------------------------------------------------------- one frame, table layout + card layout
// jsdom has no layout: a stub gives an element a box unless it or an ancestor has class d-none (like CSS would).
function stubLayout(w) {
    w.Element.prototype.getClientRects = function () {
        for (let n = this; n && n.nodeType === 1; n = n.parentNode) if (n.classList.contains("d-none")) return [];
        return [{}];
    };
}
// two row groups with the same checkbox class inside one table: one is the table layout, the other the cards.
const MIXED = (tableRowsCls, cardsCls) => `<table id="t" data-hub-select="input.rc" data-hub-select-count="#cnt">
  <thead><tr><th data-hub-select-all></th></tr></thead>
  <tbody class="${tableRowsCls}">${rows([1, 2, 3])}</tbody>
  <tbody class="${cardsCls}">${rows([1, 2, 3])}</tbody></table><span id="cnt"></span>`;
test("table and card layout in one frame: the one hidden by a class is not counted twice", async () => {
    const dom = new JSDOM(`<!doctype html><body>${MIXED("", "d-none")}</body>`, { url: "http://localhost/l", runScripts: "outside-only" });
    const w = dom.window;
    stubLayout(w);
    w.eval(selCode);
    await tick(w, 5);
    click(w, head(w));
    assert.deepStrictEqual(w.HubSelect.get("#t"), ["1", "2", "3"]);
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 3");
    assert.strictEqual(head(w).checked, true);
    // the hidden twins follow the shown ones
    assert.strictEqual(w.document.querySelectorAll("input.rc:checked").length, 6);
    // layout flips (media query): the other side is shown now; same count, header still fully checked
    const [a, b] = w.document.querySelectorAll("#t tbody");
    a.className = "d-none"; b.className = "";
    w.dispatchEvent(new w.Event("resize"));
    await tick(w, 200);
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 3");
    assert.strictEqual(head(w).checked, true);
    click(w, w.document.querySelector("#t tbody:not(.d-none) input.rc"));
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 2");
    assert.strictEqual(head(w).indeterminate, true);
    click(w, head(w));
    assert.strictEqual($(w, "#cnt").textContent, "Đã chọn 3");
});
test("a table with no layout box at all (hidden tab) falls back to the inline check", async () => {
    const dom = new JSDOM(`<!doctype html><body>${MIXED("", "d-none")}</body>`, { url: "http://localhost/l", runScripts: "outside-only" });
    const w = dom.window;
    w.eval(selCode);                 // no stub: getClientRects() is [] everywhere, like jsdom or a hidden tab
    await tick(w, 5);
    click(w, head(w));
    assert.strictEqual(w.HubSelect.get("#t").length, 3);
});
test("require() without a window does not throw", async () => {
    const m = { exports: {} };
    new Function("module", selCode)(m);
    assert.deepStrictEqual(m.exports.HubSelect.get("#x"), []);
});

(async () => {
    for (const [name, fn] of tests) {
        try { await fn(); results.push({ name, ok: true }); }
        catch (e) { results.push({ name, ok: false, err: String((e && e.stack) || e) }); }
    }
    process.stdout.write(JSON.stringify(results), () => process.exit(0));
})();
