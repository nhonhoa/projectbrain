/* Quick feature search: Ctrl/Cmd+K, arrows, Enter, Esc. Vanilla JS, no dependency.
 * All text is inserted with textContent / setAttribute, never as HTML. */
(function (root) {
  "use strict";

  var LIMIT = 8;

  function normalize(text) {
    return String(text || "")
      .toLowerCase()
      .replace(/đ/g, "d")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function tokensOf(query) {
    return normalize(query).split(/\s+/).filter(Boolean);
  }

  /* Entries matching every token, best first (stable), at most `limit`. */
  function search(entries, query, limit) {
    var tokens = tokensOf(query);
    if (!tokens.length) return [];
    var scored = [];
    entries.forEach(function (entry, index) {
      var label = normalize(entry.label);
      var keywords = (entry.keywords || []).map(normalize);
      var haystack = [label, normalize(entry.brief), normalize(entry.path), keywords.join(" ")].join(" ");
      var score = 0;
      for (var i = 0; i < tokens.length; i++) {
        var t = tokens[i];
        if (haystack.indexOf(t) === -1) return;
        if (label.indexOf(t) === 0) score += 30;
        else if (label.indexOf(t) !== -1) score += 20;
        else if (keywords.some(function (k) { return k.indexOf(t) === 0; })) score += 15;
        else score += 5;
      }
      scored.push({ entry: entry, score: score, index: index });
    });
    scored.sort(function (a, b) { return b.score - a.score || a.index - b.index; });
    return scored.slice(0, limit || LIMIT).map(function (s) { return s.entry; });
  }

  root.HubNavSearch = { normalize: normalize, search: search };
  if (typeof module !== "undefined" && module.exports) module.exports = root.HubNavSearch;
  if (typeof document === "undefined") return;

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function init(box) {
    if (box.getAttribute("data-ready")) return;
    box.setAttribute("data-ready", "1");
    var input = box.querySelector(".hub-nav-search__input");
    var results = box.querySelector(".hub-nav-search__results");
    var data = document.getElementById(box.getAttribute("data-entries-id"));
    var guideUrl = box.getAttribute("data-guide-url");
    var emptyText = box.getAttribute("data-empty-text") || "No matching feature.";
    var guideText = box.getAttribute("data-guide-text") || "Open the user guide";
    var entries = [];
    try { entries = JSON.parse(data ? data.textContent : "[]"); } catch (e) { entries = []; }
    var found = [];
    var active = -1;

    function close() {
      results.hidden = true;
      input.setAttribute("aria-expanded", "false");
      active = -1;
    }

    function highlight(index) {
      var links = results.querySelectorAll(".hub-nav-search__item");
      active = links.length ? (index + links.length) % links.length : -1;
      Array.prototype.forEach.call(links, function (a, i) {
        a.classList.toggle("is-active", i === active);
      });
    }

    function render() {
      while (results.firstChild) results.removeChild(results.firstChild);
      found = search(entries, input.value, LIMIT);
      active = -1;
      if (!tokensOf(input.value).length) { close(); return; }
      if (!found.length) results.appendChild(el("div", "hub-nav-search__empty", emptyText));
      found.forEach(function (entry) {
        var a = el("a", "hub-nav-search__item");
        a.setAttribute("href", entry.url);
        a.setAttribute("role", "option");
        a.appendChild(el("span", "hub-nav-search__label", entry.label));
        if (entry.brief) a.appendChild(el("span", "hub-nav-search__brief", entry.brief));
        if (entry.path) a.appendChild(el("span", "hub-nav-search__path", entry.path));
        results.appendChild(a);
      });
      if (guideUrl) {
        var footer = el("div", "hub-nav-search__footer");
        var link = el("a", null, guideText);
        link.setAttribute("href", guideUrl);
        footer.appendChild(link);
        results.appendChild(footer);
      }
      results.hidden = false;
      input.setAttribute("aria-expanded", "true");
    }

    input.addEventListener("input", render);
    input.addEventListener("focus", function () { if (input.value) render(); });
    input.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown") { event.preventDefault(); if (results.hidden) render(); highlight(active + 1); }
      else if (event.key === "ArrowUp") { event.preventDefault(); highlight(active - 1); }
      else if (event.key === "Enter") {
        var target = found[active >= 0 ? active : 0];
        if (target) { event.preventDefault(); window.location.href = target.url; }
      } else if (event.key === "Escape") { close(); }
    });
    document.addEventListener("click", function (event) {
      if (!box.contains(event.target)) close();
    });
    document.addEventListener("keydown", function (event) {
      if ((event.ctrlKey || event.metaKey) && String(event.key).toLowerCase() === "k") {
        event.preventDefault();
        input.focus();
        input.select();
      }
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-hub-nav-search]"), init);
})(typeof window !== "undefined" ? window : globalThis);
