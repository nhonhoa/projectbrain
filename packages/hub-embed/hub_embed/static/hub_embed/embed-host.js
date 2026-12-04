/* hub-embed host side: runs on the PARENT page that contains the iframe. Plain ES2017, no dependencies.
 *
 *   HubEmbed.mount(iframe, {getLaunchUrl: async () => url, onError: (err) => {},
 *                           onEvent: (name, data) => {}})
 *
 * Sets iframe.src from getLaunchUrl() and handles messages sent by the page inside the iframe:
 *   {type: 'hub-embed:refresh'}             -> getLaunchUrl() again, reload the iframe
 *   {type: 'hub-embed:resize', height: n}   -> iframe.style.height = n px
 *   {type: 'hub-embed:event', name, data}   -> onEvent(name, data)
 *   {type: 'hub-embed:navigate', path}      -> onEvent('navigate', {path})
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
