// embed-frame.js and embed-host.js under jsdom: modal messages and scrolling. Prints JSON results.
// Usage: node run_embed.js <static dir>
// jsdom has no layout, so rects, scrollIntoView and window scrolling are stubbed. Not covered (needs a real
// browser): where a real Bootstrap modal is painted.
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const dir = process.argv[2];
const frameJs = fs.readFileSync(path.join(dir, "embed-frame.js"), "utf8");
const hostJs = fs.readFileSync(path.join(dir, "embed-host.js"), "utf8");
const tick = () => new Promise((r) => setTimeout(r, 20));

function framePage(body, init) {
    const dom = new JSDOM(`<!DOCTYPE html><html><body>${body}</body></html>`,
        { runScripts: "dangerously", url: "http://frame.test/page" });
    const w = dom.window;
    const sent = [];
    Object.defineProperty(w, "parent", { value: { postMessage: (m) => sent.push(m) }, configurable: true });
    w.eval(frameJs);
    w.HubEmbedFrame.init(init || {});
    const modals = () => sent.filter((m) => m.type === "hub-embed:modal");
    return { w, d: w.document, sent, modals };
}

function hostPage(options, iframeTop) {
    const dom = new JSDOM('<!DOCTYPE html><html><body><iframe id="f"></iframe></body></html>',
        { runScripts: "dangerously", url: "http://host.test/" });
    const w = dom.window;
    const iframe = w.document.getElementById("f");
    const log = [];
    const state = { top: iframeTop };
    w.innerHeight = 800;
    w.scrollX = 0;
    w.scrollY = 1000;
    iframe.getBoundingClientRect = () => ({ top: state.top, left: 0, width: 300, height: 3000 });
    iframe.scrollIntoView = (o) => { log.push(["intoView", o]); w.scrollY += state.top; state.top = 0; };
    w.scrollBy = (x, y) => { log.push(["scrollBy", x, y]); w.scrollY += y; state.top -= y; };
    w.scrollTo = (x, y) => { log.push(["scrollTo", x, y]); state.top += w.scrollY - y; w.scrollY = y; };
    w.eval(hostJs);
    const events = [];
    w.HubEmbed.mount(iframe, Object.assign({
        getLaunchUrl: () => "http://frame.test/launch",
        onEvent: (name, data) => events.push([name, data]),
    }, options || {}));
    const send = async (data, origin) => {
        await tick();
        w.dispatchEvent(new w.MessageEvent("message",
            { data, origin: origin || "http://frame.test", source: iframe.contentWindow }));
    };
    return { w, log, events, state, send };
}

(async () => {
    const out = {};

    // Bootstrap: body.modal-open + .modal.show, box = .modal-dialog
    const bs = framePage('<div class="modal" id="m"><div class="modal-dialog">x</div></div>');
    out.bsInitial = bs.modals();
    const m = bs.d.getElementById("m");
    m.querySelector(".modal-dialog").getBoundingClientRect = () => ({ top: 1200 });
    m.style.display = "block";
    m.classList.add("show");
    bs.d.body.classList.add("modal-open");
    await tick();
    out.bsOpen = bs.modals();
    m.classList.remove("show");
    m.style.display = "none";
    bs.d.body.classList.remove("modal-open");
    await tick();
    out.bsClosed = bs.modals();

    // generic: <dialog open>, [aria-modal], a hidden aria-modal does not count
    const gen = framePage('<div aria-modal="true" hidden id="tpl"></div>');
    await tick();
    out.hiddenAria = gen.modals();
    const dlg = gen.d.createElement("dialog");
    gen.d.body.appendChild(dlg);
    dlg.setAttribute("open", "");
    await tick();
    out.dialogOpen = gen.modals();
    dlg.removeAttribute("open");
    await tick();
    out.dialogClosed = gen.modals();

    // manual API, and modal: false turns detection off
    const man = framePage('<div class="modal show" id="m2"></div>', { modal: false });
    await tick();
    out.disabledDetect = man.modals();
    man.w.HubEmbedFrame.modal(true, { top: 300 });
    man.w.HubEmbedFrame.modal(true);
    man.w.HubEmbedFrame.modal(false);
    out.manual = man.modals();

    // custom selector
    const cus = framePage('<div class="my-pop" id="p"></div>', { modalSelector: ".my-pop.on" });
    cus.d.getElementById("p").classList.add("on");
    await tick();
    out.customSelector = cus.modals();

    // host: iframe top off screen -> scroll, close -> restore
    const h = hostPage({}, -900);
    await h.send({ type: "hub-embed:modal", open: true, top: 0 });
    out.hostOpenLog = h.log.slice();
    out.hostOpenY = h.w.scrollY;
    await h.send({ type: "hub-embed:modal", open: false });
    out.hostCloseLog = h.log.slice();
    out.hostCloseY = h.w.scrollY;
    out.hostEvents = h.events;

    // host: box `top` px below the iframe top
    const ht = hostPage({}, -900);
    await ht.send({ type: "hub-embed:modal", open: true, top: 500 });
    out.hostTopLog = ht.log;

    // host: already visible -> no scroll
    const hv = hostPage({}, 100);
    await hv.send({ type: "hub-embed:modal", open: true, top: 0 });
    out.hostVisibleLog = hv.log;

    // host: user scrolled while open -> no restore
    const hu = hostPage({}, -900);
    await hu.send({ type: "hub-embed:modal", open: true, top: 0 });
    hu.w.scrollY += 300;
    await hu.send({ type: "hub-embed:modal", open: false });
    out.hostUserScrolledLog = hu.log;

    // host: options off
    const ho = hostPage({ scrollOnModal: false }, -900);
    await ho.send({ type: "hub-embed:modal", open: true, top: 0 });
    out.hostOffLog = ho.log;
    out.hostOffEvents = ho.events;
    const hr = hostPage({ restoreScrollOnModal: false }, -900);
    await hr.send({ type: "hub-embed:modal", open: true, top: 0 });
    await hr.send({ type: "hub-embed:modal", open: false });
    out.hostNoRestoreLog = hr.log;

    // host: wrong origin ignored
    const hx = hostPage({}, -900);
    await hx.send({ type: "hub-embed:modal", open: true, top: 0 }, "http://evil.test");
    out.hostWrongOriginLog = hx.log;

    process.stdout.write(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
