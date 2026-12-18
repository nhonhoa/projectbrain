/* Client-side filter of the guide page. Vanilla JS, no dependency. */
(function () {
  "use strict";

  function normalize(text) {
    return String(text || "")
      .toLowerCase()
      .replace(/đ/g, "d")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "");
  }

  function init(root) {
    var input = root.querySelector(".hub-nav-guide__filter");
    var empty = root.querySelector(".hub-nav-guide__empty");
    if (!input) return;
    var items = Array.prototype.map.call(root.querySelectorAll(".hub-nav-guide__item"), function (el) {
      return { el: el, text: normalize(el.textContent) };
    });
    var groups = root.querySelectorAll(".hub-nav-guide__group");
    input.addEventListener("input", function () {
      var tokens = normalize(input.value).split(/\s+/).filter(Boolean);
      var shown = 0;
      items.forEach(function (item) {
        var ok = tokens.every(function (t) { return item.text.indexOf(t) !== -1; });
        item.el.hidden = !ok;
        if (ok) shown += 1;
      });
      Array.prototype.forEach.call(groups, function (group) {
        group.hidden = !group.querySelector(".hub-nav-guide__item:not([hidden])");
      });
      if (empty) empty.hidden = shown !== 0;
    });
  }

  if (typeof document !== "undefined") {
    var roots = document.querySelectorAll("[data-hub-nav-guide]");
    Array.prototype.forEach.call(roots, init);
  }
})();
