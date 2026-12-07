// jsdom tests for number reading in hub-ui.js / hub-grid.js: shared parse cases, HubNumber inputs,
// HubTable sort. Usage: node run_number.js <hub-ui.js> <hub-grid.js> <cases.json>  (NODE_PATH -> jsdom)
// Prints one JSON object that test_number_input.py asserts on.
const fs = require("fs");
const { JSDOM } = require("jsdom");
const [uiPath, gridPath, casesPath] = process.argv.slice(2);
const ui = fs.readFileSync(uiPath, "utf8");
const grid = fs.readFileSync(gridPath, "utf8");
const cases = JSON.parse(fs.readFileSync(casesPath, "utf8")).cases;

function make(locale, body) {
    const attr = locale ? ` data-hub-locale="${locale}"` : "";
    const dom = new JSDOM(`<!doctype html><html${attr}><head></head><body>${body || ""}</body></html>`,
        { url: "http://localhost/x", runScripts: "outside-only" });
    dom.window.console.warn = () => {};
    dom.window.eval(ui);
    dom.window.eval(grid);
    return dom.window;
}
const fire = (w, el, type, init) => el.dispatchEvent(
    type === "keydown" ? new w.KeyboardEvent(type, Object.assign({ bubbles: true }, init))
        : new w.Event(type, { bubbles: true }));
const state = (el) => ({
    value: el.value, invalid: el.classList.contains("is-invalid"), message: el.validationMessage,
});

const out = { parse: [], inputs: {}, sort: {}, display: {}, locales: {}, marks: {} };

// 1. Shared cases: HubNumber.check (tells empty from malformed) and HubFmt.parseNumber.
for (const locale of ["vi-VN", "en-US", "none"]) {
    const w = make(locale === "none" ? null : locale, '<input id="n" data-hub-number="9">');
    const el = w.document.getElementById("n");
    for (const c of cases) {
        // An input drops line breaks from .value; feed check() a plain object to keep the text as is.
        const r = w.HubNumber.check({ value: c.text, dataset: { hubNumber: "9" } });
        const entry = { locale, text: c.text, error: !!r.error, value: r.value };
        if (locale !== "none") entry.fmt = w.HubFmt.parseNumber(c.text);
        out.parse.push(entry);
    }
    void el;
}

// 2. Typing into inputs. type() sets the text, fires input, then optionally commits.
function scenario(locale, attr, text, commit) {
    const w = make(locale, `<form id="f"><input id="n" name="n" data-hub-number${attr}></form>`);
    const el = w.document.getElementById("n");
    el.value = text;
    fire(w, el, "input");
    const typing = state(el);
    if (commit === "change") fire(w, el, "change");
    if (commit === "enter") fire(w, el, "keydown", { key: "Enter" });
    return {
        typing, after: state(el), get: w.HubNumber.get(el),
        formValid: w.document.getElementById("f").checkValidity(),
    };
}
const S = out.inputs;
S.dotDecimal = scenario("vi-VN", "", "32.5", "change");
S.grouped = scenario("vi-VN", "", "1234567,50", "change");
S.enter = scenario("vi-VN", "", "32.5", "enter");
S.malformed = scenario("vi-VN", "", "5k5", "change");
S.integerWithFraction = scenario("vi-VN", '="0"', "32,5", "change");
S.integerOk = scenario("vi-VN", '="0"', "1.234", "enter");
S.tooManyPlaces = scenario("vi-VN", "", "1,239", "change");
S.empty = scenario("vi-VN", "", "   ", "change");
S.negative = scenario("vi-VN", "", "-1234,5", "change");
S.big = scenario("vi-VN", "", "12345678901234567890,25", "change");
S.enUS = scenario("en-US", "", "1234567.5", "change");
S.noLocale = scenario(null, '="0"', "32,5", "change");
S.noLocaleEnter = scenario(null, "", "1.234", "enter");
S.unknownLocale = scenario("xx-XX", "", "5k5", "change");

// Error clears as soon as the text is right again; committing twice does not change the value.
{
    const w = make("vi-VN", '<input id="n" data-hub-number>');
    const el = w.document.getElementById("n");
    el.value = "abc"; fire(w, el, "input"); fire(w, el, "change");
    el.value = "1234"; fire(w, el, "input");
    S.fixed = state(el);
    fire(w, el, "change"); fire(w, el, "change"); fire(w, el, "keydown", { key: "Enter" });
    S.idempotent = { value: el.value, get: w.HubNumber.get(el) };
    el.value = "abc"; fire(w, el, "change");
    w.HubNumber.set(el, "12345.5");
    S.set = Object.assign(state(el), { get: w.HubNumber.get(el) });
    w.HubNumber.set(el, null);
    S.setNull = el.value;
}
{
    const w = make(null, '<input id="n" data-hub-number="0">');
    const el = w.document.getElementById("n");
    w.HubNumber.set(el, 12345.5);
    S.setNoLocale = { value: el.value, get: w.HubNumber.get(el) };
}
const loaded = (w) => new Promise((done) => (w.document.readyState === "loading"
    ? w.document.addEventListener("DOMContentLoaded", () => done()) : done()));

(async () => {
// A prefilled malformed value is flagged on load, never rewritten.
{
    const w = make("vi-VN", '<input id="a" data-hub-number="0" value="12,5"><input id="b" data-hub-number value="32.5">');
    await loaded(w);
    S.prefillBad = state(w.document.getElementById("a"));
    S.prefillOk = state(w.document.getElementById("b"));
}

// 3. HubTable numeric sort of cell text.
for (const locale of [null, "vi-VN", "en-US"]) {
    const texts = locale === "en-US" ? ["1,250", "98.5", "300 USD"] : ["1.250", "32.5", "300 ₫"];
    const rows = texts.map((t) => `<tr><td>${t}</td></tr>`).join("");
    const w = make(locale, `<div data-hub-table data-fit="off"><table><thead><tr><th data-sort="num">n</th></tr></thead><tbody>${rows}</tbody></table></div>`);
    await loaded(w);
    w.document.querySelector("th").click();
    out.sort[locale || "none"] = Array.from(w.document.querySelectorAll("tbody td")).map((td) => td.textContent);
}

// 4. Display formatting and the two display readers.
for (const locale of [null, "vi-VN", "en-US"]) {
    const w = make(locale, "");
    out.display[locale || "none"] = {
        number: w.HubFmt.number("1234567.5", 2), vnd: w.HubFmt.vnd(1234567), decimal: w.HubFmt.decimal("1234.50"),
        locale: w.HubFmt.locale(), parse: w.HubFmt.parseNumber("32.5"),
        grid: ["250.000", "1,234", "32.5", "1.234,5"].map((t) => w.HubGrid.parseNumber(t)),
    };
}
{
    const w = make(null, "");
    out.locales = JSON.parse(JSON.stringify(w.HubFmt.locales));
}
out.marks = (() => {
    const m = /const DECIMAL_MARKS = (\{[^}]*\});/.exec(grid);
    return m ? Function(`return ${m[1]}`)() : null;
})();
process.stdout.write(JSON.stringify(out));
})();
