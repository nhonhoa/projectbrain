// HubLazyRows (hub-ui.js) under jsdom with a stub IntersectionObserver. Prints JSON results.
// Usage: node run_lazy.js <hub-ui.js>
const fs = require("fs");
const { JSDOM } = require("jsdom");
const code = fs.readFileSync(process.argv[2], "utf8");
const inline = code.replace(/<\/script/gi, "<\/script");
const rows = (n) => Array.from({ length: n }, (_, i) => `<tr class="r" id="r${i}"></tr>`).join("");
const dom = new JSDOM(`<!DOCTYPE html><html><head><script>${inline}</script></head><body>
  <div id="box" style="overflow-y:auto"><table><tbody id="list">${rows(40)}</tbody></table></div></body></html>`,
  { runScripts: "dangerously", url: "http://localhost/" });
const w = dom.window;
const made = [];
w.IntersectionObserver = class {
  constructor(cb, opts) { this.cb = cb; this.opts = opts; this.targets = []; this.gone = false; made.push(this); }
  observe(el) { this.targets.push(el.id); }
  disconnect() { this.gone = true; }
};
const list = w.document.getElementById("list");
let more = true, loads = 0;
const lazy = w.HubLazyRows.attach({
  list, row: "tr.r", scroller: "#box", hasMore: () => more, load: () => { loads++; },
});
const out = {};
lazy.observe();
out.first = { targets: made[0].targets, margin: made[0].opts.rootMargin, rootIsBox: made[0].opts.root === w.document.getElementById("box") };
made[0].cb([{ isIntersecting: false }]); out.notYet = loads;
made[0].cb([{ isIntersecting: true }]); out.fired = loads;
lazy.observe();
out.reobserved = { oldGone: made[0].gone, count: made.length };
more = false; lazy.observe();
out.noMore = { count: made.length, gone: made[made.length - 1].gone };
more = true;
const small = w.HubLazyRows.attach({ list, row: "tr.r", prefetchRows: 100, hasMore: () => true, load() {} });
small.observe();
const last = made[made.length - 1];
const d2 = w.document.createElement("div");
d2.innerHTML = '<div id="inner" style="overflow-y:auto"><table><tbody>' + rows(20) + '</tbody></table></div>';
w.document.body.appendChild(d2);
w.HubLazyRows.attach({ list: d2, row: "tr.r", scroller: "#inner", hasMore: () => true, load() {} }).observe();
out.descendantRoot = made[made.length - 1].opts.root === w.document.getElementById("inner");
out.clamped = { target: last.targets[0], rootIsNull: last.opts.root === null };
console.log(JSON.stringify(out));
