/* hub-embed host side: runs on the PARENT page that contains the iframe. Plain ES2017, no dependencies.
 *
 *   HubEmbed.mount(iframe, {getLaunchUrl: async () => url, onError: (err) => {},
 *                           onEvent: (name, data) => {}, scrollOnModal: true, restoreScrollOnModal: true})
 *
 * Sets iframe.src from getLaunchUrl() and handles messages sent by the page inside the iframe:
 *   {type: 'hub-embed:refresh'}             -> getLaunchUrl() again, reload the iframe
 *   {type: 'hub-embed:resize', height: n}   -> iframe.style.height = n px
 *   {type: 'hub-embed:event', name, data}   -> onEvent(name, data)
 *   {type: 'hub-embed:navigate', path}      -> onEvent('navigate', {path})
 *   {type: 'hub-embed:modal', open, top}    -> open: scroll the popup into view (unless scrollOnModal: false);
 *                                              close: restore the scroll (unless restoreScrollOnModal: false);
 *                                              then onEvent('modal', {open, top})
 * A sticky header on the parent page: give the iframe `scroll-margin-top: <header height>`.
 * Messages are accepted ONLY from the iframe's own window AND the origin of its current launch URL.
 */
(function (global) {
  'use strict';

  function mount(iframe, options) {
    var opts = options || {};
    var origin = null;
    var loading = null;

    function load() {
      if (loading) { return loading; }
      loading = Promise.resolve()
        .then(function () { return opts.getLaunchUrl(); })
        .then(function (url) {
          origin = new URL(url, global.location.href).origin;
          iframe.src = url;
        })
        .catch(function (err) { if (opts.onError) { opts.onError(err); } })
        .then(function () { loading = null; });
      return loading;
    }

    function onMessage(event) {
      if (event.source !== iframe.contentWindow || event.origin !== origin) { return; }
      var data = event.data || {};
      if (data.type === 'hub-embed:refresh') {
        load();
      } else if (data.type === 'hub-embed:resize') {
        var height = Number(data.height);
        if (isFinite(height) && height > 0) { iframe.style.height = Math.ceil(height) + 'px'; }
      } else if (data.type === 'hub-embed:event' && typeof data.name === 'string' && data.name) {
        emit(data.name, data.data);
      } else if (data.type === 'hub-embed:navigate' && typeof data.path === 'string') {
        emit('navigate', {path: data.path});
      } else if (data.type === 'hub-embed:modal') {
        var top = Number(data.top);
        top = isFinite(top) && top > 0 ? top : 0;
        if (data.open) { modalOpened(top); } else { modalClosed(); }
        emit('modal', {open: Boolean(data.open), top: top});
      }
    }

    // The iframe is as tall as its content, so a position:fixed popup inside sits at the iframe's top (or at
    // `top` px below it), possibly off screen. Scroll it into view; on close, put the page back where it was
    // unless the user scrolled meanwhile.
    var saved = null;

    function scrollers() {
      var list = [];
      for (var el = iframe.parentElement; el; el = el.parentElement) {
        if (el.scrollHeight > el.clientHeight || el.scrollWidth > el.clientWidth) { list.push(el); }
      }
      return list;
    }

    function positions(list) {
      return {
        x: global.scrollX, y: global.scrollY,
        els: list.map(function (el) { return [el, el.scrollLeft, el.scrollTop]; }),
      };
    }

    function modalOpened(top) {
      if (opts.scrollOnModal === false) { return; }
      var viewport = global.innerHeight || document.documentElement.clientHeight;
      var boxY = iframe.getBoundingClientRect().top + top;
      if (boxY >= 0 && boxY < viewport * 0.75) { return; }   // already visible
      var list = scrollers();
      var before = positions(list);
      iframe.scrollIntoView({block: 'start'});
      if (top > 0) {
        var margin = 16;
        var y = iframe.getBoundingClientRect().top + top - margin;
        if (y > 0) { global.scrollBy(0, y); }
      }
      if (!saved) { saved = {before: before, after: positions(list)}; }
    }

    function modalClosed() {
      var s = saved;
      saved = null;
      if (!s || opts.scrollOnModal === false || opts.restoreScrollOnModal === false) { return; }
      var near = function (a, b) { return Math.abs(a - b) < 2; };
      s.after.els.forEach(function (entry, i) {
        var el = entry[0];
        if (near(el.scrollLeft, entry[1]) && near(el.scrollTop, entry[2])) {
          el.scrollLeft = s.before.els[i][1];
          el.scrollTop = s.before.els[i][2];
        }
      });
      if (near(global.scrollX, s.after.x) && near(global.scrollY, s.after.y)) {
        global.scrollTo(s.before.x, s.before.y);
      }
    }

    function emit(name, data) {
      if (!opts.onEvent) { return; }
      try { opts.onEvent(name, data); } catch (err) { if (opts.onError) { opts.onError(err); } }
    }

    global.addEventListener('message', onMessage);
    load();
    return {
      reload: load,
      destroy: function () { global.removeEventListener('message', onMessage); },
    };
  }

  global.HubEmbed = {mount: mount};
})(window);
