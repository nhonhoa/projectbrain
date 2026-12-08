// HubFrame (hub-ui.js) under jsdom: the loading state of iframes. Prints JSON results.
// Usage: node run_frame.js <hub-ui.js>
// jsdom does not fetch iframe documents, so `load` is dispatched by hand. Not covered here (needs a real
// browser): the spinner's look and animation.
const fs = require("fs");
const { JSDOM } = require("jsdom");

const code = fs.readFileSync(process.argv[2], "utf8");
const tick = () => new Promise((r) => setTimeout(r, 20));

// The script sits in <head> and runs while the page is still being parsed, the normal setup.
function page(body = "") {
    const inline = code.replace(/<\/script/gi, "<\/script");
    return new JSDOM(`<!DOCTYPE html><html><head><script>${inline}</script></head><body>${body}</body></html>`,
        { runScripts: "dangerously", url: "http://localhost/" });
}

const state = (f) => ({
    image: f.style.backgroundImage, repeat: f.style.backgroundRepeat, position: f.style.backgroundPosition,
    width: f.style.width, height: f.style.height, src: f.getAttribute("src"),
});
const load = (f) => f.dispatchEvent(new f.ownerDocument.defaultView.Event("load"));

(async () => {
    const out = {};
    const { window } = page('<iframe id="parsed" src="http://localhost/slow"></iframe><iframe id="bare"></iframe>');
    const d = window.document;
    const make = (attrs) => {
        const f = d.createElement("iframe");
        for (const [k, v] of Object.entries(attrs)) f.setAttribute(k, v);
        return f;
    };
    const add = async (attrs) => { const f = make(attrs); d.body.appendChild(f); await tick(); return f; };

    // parsed by the page after the script; read before jsdom's window load
    await Promise.resolve();
    out.parsed = state(d.getElementById("parsed"));
    load(d.getElementById("parsed"));
    out.parsedLoaded = state(d.getElementById("parsed"));

    // script at the end of <body>: the iframes above it may have loaded before it could listen
    const atEnd = new JSDOM('<!DOCTYPE html><body><iframe src="http://localhost/early"></iframe><iframe></iframe>' +
        '<iframe src="http://localhost/lazy" loading="lazy"></iframe>' +
        `<script>${code.replace(/<\/script/gi, "<\\/script")}</script></body>`,
        { runScripts: "dangerously", url: "http://localhost/" });
    const early = () => [...atEnd.window.document.querySelectorAll("iframe")].map(state);
    out.earlyBefore = early();
    await tick();
    out.earlyAfter = early();

    const real = await add({ src: "http://localhost/doc", style: "width: 320px; height: 200px" });
    out.inserted = state(real);
    out.sameNode = real.parentNode === d.body;
    load(real);
    out.loaded = state(real);

    const srcdoc = await add({ srcdoc: "<p>x</p>" });
    load(srcdoc);
    out.srcdocLoaded = state(srcdoc);

    const none = await add({});
    load(none);
    out.noSrc = state(none);
    none.setAttribute("src", "http://localhost/later");
    load(none);
    out.noSrcThenSrc = state(none);

    const blank = await add({ src: "about:blank" });
    load(blank);
    out.blank = state(blank);

    out.off = state(await add({ src: "http://localhost/a", "data-hub-frame": "off" }));

    const own = await add({ src: "http://localhost/a", style: 'background-image: url("own.png")' });
    out.own = state(own);
    load(own);
    out.ownLoaded = state(own);

    const styled = await add({ src: "http://localhost/a", style: "background-repeat: repeat-x" });
    load(styled);
    out.restored = state(styled);

    // nested in an inserted subtree: innerHTML and a cloned <template>
    const box = d.createElement("div");
    box.innerHTML = '<section><iframe id="inner" src="http://localhost/b"></iframe></section>';
    d.body.appendChild(box);
    const tpl = d.createElement("template");
    tpl.innerHTML = '<div><iframe id="cloned" src="http://localhost/c"></iframe></div>';
    d.body.appendChild(tpl.content.cloneNode(true));
    await tick();
    out.inner = state(d.getElementById("inner"));
    out.cloned = state(d.getElementById("cloned"));

    // a copy of a waiting iframe carries the spinner style and must lose it too
    const copy = d.getElementById("inner").cloneNode();
    copy.id = "copy";
    d.body.appendChild(copy);
    await tick();
    load(copy);
    out.copyLoaded = state(copy);

    // script added to a page that has already finished loading
    const late = new JSDOM('<!DOCTYPE html><body><iframe src="http://localhost/done"></iframe><iframe></iframe></body>',
        { runScripts: "outside-only", url: "http://localhost/" });
    await tick();
    out.readyState = late.window.document.readyState;
    late.window.eval(code);
    await tick();
    out.existing = [...late.window.document.querySelectorAll("iframe")].map(state);

    process.stdout.write(JSON.stringify(out));
    process.exit(0);
})().catch((e) => { console.error(e); process.exit(1); });
