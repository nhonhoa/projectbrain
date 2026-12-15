// HubConfirm (hub-ui.js) and the Bootstrap-free UIDialog (ui_dialog.html) under jsdom. Prints JSON results.
// Usage: node run_confirm.js <hub-ui.js> <ui_dialog.html>
// Not covered here (needs a real browser): the look of the dialog, a real htmx request.
const fs = require("fs");
const { JSDOM, VirtualConsole } = require("jsdom");

const hubUi = fs.readFileSync(process.argv[2], "utf8");
const dialog = fs.readFileSync(process.argv[3], "utf8").match(/<script>([\s\S]*?)<\/script>/)[1];
const tick = (ms = 5) => new Promise((r) => setTimeout(r, ms));

function page(body, withDialog = true) {
    const dom = new JSDOM(`<!DOCTYPE html><html><body>${body}</body></html>`,
        { runScripts: "outside-only", url: "http://localhost/", virtualConsole: new VirtualConsole() });
    dom.window.eval(hubUi);
    if (withDialog) dom.window.eval(dialog);
    return dom.window;
}

(async () => {
    const out = {};
    let w = page(`
        <button id="h" hx-post="/x" hx-confirm="Xóa?" data-hub-confirm-variant="danger" data-hub-confirm-ok="Xóa">Xóa</button>
        <button id="plain" hx-post="/y">Lưu</button>
        <form id="f" action="/z" data-hub-confirm="Áp dụng?" data-hub-confirm-ok="Áp dụng" data-hub-busy-submit>
            <input name="q" value="1">
            <button id="s1" name="apply" value="1">Áp dụng</button>
            <button id="s2" name="apply" value="del" data-hub-confirm="Xóa hết?">Xóa</button>
        </form>
        <form id="hx" hx-post="/h" data-hub-confirm="Không được hỏi hai lần?"><button id="hxb">Gửi</button></form>
        <form id="none"><button id="nb">Gửi</button></form>`);
    const d = w.document, $ = (id) => d.getElementById(id);
    const el = (id) => $(id);
    const shown = () => $("ui-dialog").style.display;
    const htmx = (elt, question) => {
        const calls = [];
        const evt = new w.CustomEvent("htmx:confirm", {
            bubbles: true, cancelable: true,
            detail: { question, elt, issueRequest: (skip) => calls.push(skip) },
        });
        elt.dispatchEvent(evt);
        return { evt, calls };
    };

    // htmx bridge
    let r = htmx($("h"), "Xóa bản ghi?");
    out.htmxAsk = {
        prevented: r.evt.defaultPrevented, shown: shown(), message: $("ui-dialog-message").textContent,
        okText: $("ui-dialog-ok").textContent, okClass: $("ui-dialog-ok").className,
        focusCancel: d.activeElement === $("ui-dialog-cancel"),
    };
    $("ui-dialog-ok").click();
    await tick();
    out.htmxOk = { calls: r.calls, busy: $("h").getAttribute("data-hub-busy"), shown: shown() };
    $("h").dispatchEvent(new w.CustomEvent("htmx:afterRequest", { bubbles: true }));
    out.htmxAfter = { busy: $("h").getAttribute("data-hub-busy") };
    r = htmx($("h"), "Lại?");
    $("ui-dialog-cancel").click();
    await tick();
    out.htmxCancel = { calls: r.calls, busy: $("h").getAttribute("data-hub-busy") };
    r = htmx($("plain"), "");
    out.htmxNoQuestion = { prevented: r.evt.defaultPrevented, shown: shown(), calls: r.calls };
    r = htmx($("plain"), undefined);
    out.htmxUndefined = { prevented: r.evt.defaultPrevented, shown: shown() };
    // no UIDialog: htmx keeps its native confirm
    const bare = page(`<button id="b">x</button>`, false);
    const evt = new bare.CustomEvent("htmx:confirm", { bubbles: true, cancelable: true,
        detail: { question: "?", elt: bare.document.getElementById("b"), issueRequest() {} } });
    bare.document.getElementById("b").dispatchEvent(evt);
    out.htmxNoDialog = { prevented: evt.defaultPrevented };

    // form confirm
    const seen = [];
    let busyAtSubmit = null;
    $("f").addEventListener("submit", (e) => {
        seen.push([...new w.FormData($("f"), e.submitter)]);
        busyAtSubmit = e.submitter && e.submitter.getAttribute("data-hub-busy");
        e.preventDefault();   // jsdom has no navigation
    });
    $("f").requestSubmit($("s1"));
    await tick();
    out.formAsk = {
        seen: seen.length, shown: shown(), message: $("ui-dialog-message").textContent,
        okText: $("ui-dialog-ok").textContent, okClass: $("ui-dialog-ok").className,
        s1Busy: $("s1").getAttribute("data-hub-busy"),
    };
    $("ui-dialog-ok").click();
    await tick();
    out.formOk = { seen: JSON.parse(JSON.stringify(seen)), shown: shown() };
    // the confirmed flag was one-shot
    $("f").requestSubmit($("s1"));
    await tick();
    out.formAgain = { shown: shown(), seen: seen.length };
    $("ui-dialog-cancel").click();
    await tick();
    out.formCancel = { seen: seen.length, shown: shown() };
    // button attribute wins
    $("f").requestSubmit($("s2"));
    await tick();
    out.buttonWins = { message: $("ui-dialog-message").textContent, variant: $("ui-dialog-ok").className };
    $("ui-dialog-ok").click();
    await tick();
    out.buttonOk = { last: seen[seen.length - 1] };
    // htmx form and plain form are untouched
    let hxSeen = 0;
    $("hx").addEventListener("submit", (e) => { hxSeen++; e.preventDefault(); });
    $("hx").requestSubmit($("hxb"));
    await tick();
    out.hxForm = { seen: hxSeen, shown: shown() };
    let noneSeen = 0;
    $("none").addEventListener("submit", (e) => { noneSeen++; e.preventDefault(); });
    $("none").requestSubmit($("nb"));
    out.plainForm = { seen: noneSeen, shown: shown() };

    // dialog without Bootstrap
    w = page("");
    const D = w.document, U = w.UIDialog;
    const q = (id) => D.getElementById(id);
    const state = () => ({
        input: q("ui-dialog-input").hidden, detail: q("ui-dialog-detail").hidden,
        cancelDisplay: q("ui-dialog-cancel").style.display, active: D.activeElement && D.activeElement.id,
        okClass: q("ui-dialog-ok").className, icon: q("ui-dialog-icon").className,
        svg: !!q("ui-dialog-icon").querySelector("svg"),
    });
    let p = U.confirm("A?");
    out.dlgConfirm = state();
    q("ui-dialog-ok").click(); await p;
    p = U.prompt("Lý do?", { value: "x" });
    await tick(60);
    out.dlgPrompt = state();
    q("ui-dialog-input").value = "ok"; q("ui-dialog-ok").click(); await p;
    p = U.alert("B", { detail: "chi tiết", variant: "success" });
    out.dlgDetail = state();
    q("ui-dialog-ok").click(); await p;
    p = U.confirm("Xóa?", { variant: "danger" });
    out.dlgDanger = state();
    // Enter on the focused Cancel cancels; Enter on OK confirms
    q("ui-dialog-cancel").dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    out.enterOnCancel = await p;
    p = U.confirm("Xóa?", { variant: "danger" });
    q("ui-dialog-ok").dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    out.enterOnOk = await p;
    p = U.confirm("Thường?");
    q("ui-dialog-ok").dispatchEvent(new w.KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
    out.enterWarning = await p;
    U.toast("Xong", "danger");
    const toast = D.querySelector("#ui-toast-wrap > div");
    out.toast = { cls: toast.className, text: toast.textContent };
    const html = D.documentElement.outerHTML;
    out.bootstrapLeft = /\b(d-none|card|btn-primary|btn-danger|d-flex|alert-|bi-)\b/.test(
        q("ui-dialog").outerHTML + toast.outerHTML);

    // Dialog modal đang mở (top layer, phần còn lại inert): overlay và toast phải gắn vào trong nó; Esc không lọt ra.
    const w3 = page(`<dialog id="m" open><button id="mb">Xóa</button></dialog>`);
    const D3 = w3.document;
    // jsdom không có showModal()/:modal: giả lập trình duyệt thật, dialog#m là modal đang mở.
    const qsa = D3.querySelectorAll.bind(D3);
    D3.querySelectorAll = (sel) => (sel === "dialog:modal" ? [D3.getElementById("m")] : qsa(sel));
    D3.getElementById("mb").focus();
    const p3 = w3.UIDialog.confirm("Xóa?");
    const ov3 = D3.getElementById("ui-dialog");
    const esc = new w3.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true });
    let escReachedDialog = false;
    D3.getElementById("m").addEventListener("keydown", () => { escReachedDialog = true; });
    D3.getElementById("ui-dialog-cancel").dispatchEvent(esc);
    const r3 = await p3;
    w3.UIDialog.toast("Xong");
    out.inModal = { parent: ov3.parentNode.id, escPrevented: esc.defaultPrevented, escReachedDialog, result: r3,
        toastParent: D3.getElementById("ui-toast-wrap").parentNode.id };
    // Enter trong ô nhập của prompt: chặn mặc định, để keypress không bấm nút OK của dialog mở ngay sau đó.
    const w5 = page(``);
    const p5 = w5.UIDialog.prompt("Kỳ?");
    const in5 = w5.document.getElementById("ui-dialog-input");
    in5.value = "x";
    const enter5 = new w5.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true });
    in5.dispatchEvent(enter5);
    out.promptEnter = { prevented: enter5.defaultPrevented, value: await p5 };
    const w4 = page(``);
    w4.UIDialog.alert("A");
    out.noModalParent = w4.document.getElementById("ui-dialog").parentNode.nodeName;

    process.stdout.write(JSON.stringify(out));
    process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
