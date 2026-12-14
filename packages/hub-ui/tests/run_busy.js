// HubBusy (hub-ui.js) and the `action` option of UIDialog (ui_dialog.html) under jsdom. Prints JSON results.
// Usage: node run_busy.js <hub-ui.js> <ui_dialog.html>
// Not covered here (needs a real browser): the spinner's look, a real navigation after submit, bfcache itself
// (a `pageshow` with persisted=true is dispatched by hand).
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const hubUi = fs.readFileSync(process.argv[2], "utf8");
const dialog = fs.readFileSync(process.argv[3], "utf8").match(/<script>([\s\S]*?)<\/script>/)[1];
const tick = (ms = 5) => new Promise((r) => setTimeout(r, ms));

function page(body) {
    const quiet = new VirtualConsole();   // jsdom reports "navigation not implemented" on submit
    const dom = new JSDOM(`<!DOCTYPE html><html><body>${body}</body></html>`,
        { runScripts: "outside-only", url: "http://localhost/", virtualConsole: quiet });
    dom.window.eval(hubUi);
    dom.window.eval(dialog);
    return dom.window;
}

const look = (el) => ({
    busy: el.getAttribute("data-hub-busy"), aria: el.getAttribute("aria-busy"),
    loading: el.classList.contains("is-loading"), btnClass: el.classList.contains("hub-busy-btn"),
    disabled: el.disabled === undefined ? null : el.disabled, ariaDisabled: el.getAttribute("aria-disabled"),
    region: el.classList.contains("hub-loading"),
});

(async () => {
    const out = {};
    let w = page(`
        <button id="b">Lưu</button><button id="pre" disabled>X</button>
        <a id="a" href="#x" aria-disabled="false">Chia sẻ</a><div id="box"></div>
        <button id="inner" class="btn" data-loading><span class="spinner-border"></span>Xem</button>`);
    const d = w.document, B = w.HubBusy;

    // set / off
    out.on = look(B.set("b", true));
    out.isBusy = B.isBusy("#b");
    out.off = look(B.set(d.getElementById("b"), false));
    B.set("pre", true); out.preOff = look(B.set("pre", false));          // was disabled: stays disabled
    out.anchorOn = look(B.set("a", true));
    let clicks = 0;
    d.getElementById("a").addEventListener("click", () => clicks++);
    const ev = new w.MouseEvent("click", { bubbles: true, cancelable: true });
    d.getElementById("a").dispatchEvent(ev);
    out.anchorBlocked = { clicks, prevented: ev.defaultPrevented };
    out.anchorOff = look(B.set("a", false));
    d.getElementById("a").click();
    out.anchorClicksAfter = clicks;
    out.regionOn = look(B.set("box", true));
    out.regionOff = look(B.set("box", false));
    out.innerOn = look(B.set("inner", true));
    B.set("inner", false);
    out.missing = B.set("#nope", true);

    // during: resolves, rejects, one run at a time
    let release;
    let runs = 0;
    const work = () => { runs++; return new Promise((r) => { release = r; }); };
    const p1 = B.during("b", work);
    out.duringOn = look(d.getElementById("b"));
    const p2 = B.during("b", work);
    out.sameRun = { runs, same: p1 === p2 };
    release(42);
    out.duringValue = await p1;
    out.duringOff = look(d.getElementById("b"));
    try {
        await B.during("b", () => Promise.reject(new Error("boom")));
    } catch (e) { out.duringError = e.message; }
    out.duringErrorOff = look(d.getElementById("b"));
    try { await B.during("b", () => { throw new Error("sync"); }); } catch (e) { out.syncError = e.message; }
    out.syncErrorOff = look(d.getElementById("b"));
    out.noElement = await B.during(null, Promise.resolve("plain"));

    // filter bar keeps its own spinner and gets aria-busy
    w = page(`<div data-hub-filterbar id="fb"><form><button class="btn" data-loading type="submit">
        <span class="spinner-border"></span>Xem</button></form></div>`);
    w.HubFilterBar.busy("#fb", true);
    out.filterOn = look(w.document.querySelector("[data-loading]"));
    w.HubFilterBar.busy("#fb", false);
    out.filterOff = look(w.document.querySelector("[data-loading]"));

    // form submit (opt-in)
    w = page(`
        <form id="f" data-hub-busy-submit><input name="q" value="1">
            <button id="s1" name="act" value="save">Lưu</button><button id="s2" name="act" value="send">Gửi</button></form>
        <form id="plain"><button id="p1">Gửi</button></form>
        <form id="req" data-hub-busy-submit><input name="need" required><button id="r1">Gửi</button></form>
        <form id="own"><button id="o1" data-hub-busy-submit>Gửi</button><button id="o2">Khác</button></form>
        <form id="stop" data-hub-busy-submit><button id="t1">Gửi</button></form>
        <form id="dl" data-hub-busy-submit="30"><button id="dl1">Tải file</button></form>`);
    const $ = (id) => w.document.getElementById(id);
    let data = null;
    $("f").addEventListener("submit", (e) => { data = [...new w.FormData($("f"), e.submitter)]; e.target.__seen = true; });
    $("f").requestSubmit($("s2"));
    out.submitSync = { s2: look($("s2")), data };
    await tick();
    out.submitTick = { s1: look($("s1")), s2: look($("s2")) };
    w.dispatchEvent(new w.PageTransitionEvent("pageshow", { persisted: true }));
    out.afterPageshow = look($("s2"));
    $("plain").requestSubmit($("p1")); await tick();
    out.notOpted = look($("p1"));
    $("req").requestSubmit($("r1")); await tick();
    out.invalid = look($("r1"));
    $("own").requestSubmit($("o2")); await tick();
    out.ownOther = look($("o2"));
    $("own").requestSubmit($("o1")); await tick();
    out.ownButton = look($("o1"));
    $("stop").addEventListener("submit", (e) => e.preventDefault());
    $("stop").requestSubmit($("t1")); await tick();
    out.prevented = look($("t1"));
    $("dl").requestSubmit(); await tick();
    out.timeoutOn = look($("dl1"));
    await tick(60);
    out.timeoutOff = look($("dl1"));

    // UIDialog.confirm / prompt with action
    w = page("");
    const U = w.UIDialog;
    out.actions = U.actions;
    let done;
    const c = U.confirm("Chia sẻ?", { action: () => new Promise((r) => { done = r; }) });
    const ok = () => w.document.getElementById("ui-dialog-ok");
    const cancel = () => w.document.getElementById("ui-dialog-cancel");
    const shown = () => w.document.getElementById("ui-dialog").style.display;
    ok().click();
    await tick();
    out.dlgWorking = { ok: look(ok()), cancelDisabled: cancel().disabled, shown: shown() };
    w.document.getElementById("ui-dialog").dispatchEvent(new w.KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    cancel().click();
    out.dlgEscIgnored = shown();
    done("ok");
    out.dlgResult = await c;
    out.dlgAfter = { ok: look(ok()), cancelDisabled: cancel().disabled, shown: shown() };

    const failing = U.confirm("Xóa?", { action: () => Promise.reject(new Error("403")) });
    ok().click();
    try { await failing; } catch (e) { out.dlgError = e.message; }
    out.dlgErrorAfter = { ok: look(ok()), shown: shown() };

    const plain = U.confirm("Thường?");
    ok().click();
    out.dlgPlain = await plain;

    let got = null;
    const pr = U.prompt("Lý do?", { action: (v) => { got = v; return Promise.resolve(); } });
    w.document.getElementById("ui-dialog-input").value = "  ";
    ok().click();
    await tick();
    out.promptEmpty = { got, shown: shown(), busy: look(ok()).busy };
    w.document.getElementById("ui-dialog-input").value = " khách hủy ";
    ok().click();
    out.promptResult = await pr;
    out.promptGot = got;

    // a dialog opened over a working one keeps its own answer
    let first;
    const under = U.confirm("A?", { action: () => new Promise((r) => { first = r; }) });
    ok().click();
    await tick();
    const over = U.alert("B");
    first();
    out.underResult = await under;
    out.overStillShown = shown();
    ok().click();
    await over;

    // [data-hub-delete]: the dialog waits for the server, the row goes, the clicked button was busy
    w = page(`<table><tr id="row1"><td><button id="del" data-hub-delete="/api/x/1" data-confirm="Xóa?"
        data-success="Đã xóa" data-row="row1">Xóa</button></td></tr></table>`);
    await tick();
    let answer;
    w.fetch = () => new Promise((r) => { answer = r; });
    w.document.getElementById("del").click();
    await tick();
    w.document.getElementById("ui-dialog-ok").click();
    await tick();
    out.deleteWaiting = {
        ok: look(w.document.getElementById("ui-dialog-ok")).busy, button: look(w.document.getElementById("del")).busy,
        row: !!w.document.getElementById("row1"),
    };
    answer({ ok: true, status: 200, headers: { get: () => "application/json" }, json: async () => ({}) });
    await tick(20);
    out.deleteDone = {
        row: !!w.document.getElementById("row1"), shown: w.document.getElementById("ui-dialog").style.display,
    };

    process.stdout.write(JSON.stringify(out));
    process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
