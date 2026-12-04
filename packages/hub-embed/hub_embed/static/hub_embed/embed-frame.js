/* hub-embed frame side: include in pages rendered INSIDE the iframe. Plain ES2017, no dependencies.
 *
 *   HubEmbedFrame.init({refreshSelector: '[data-hub-embed-refresh]', parentOrigin: 'https://host.example',
 *                       navigate: true})                              // options optional
 *   HubEmbedFrame.emit('saved', {id: 42})                             // custom event for the host
 *
 * Posts to the parent:
 *   {type: 'hub-embed:resize', height}      whenever the document height changes
 *   {type: 'hub-embed:refresh'}             on click of an element matching refreshSelector
 *   {type: 'hub-embed:navigate', path}      on load and on history changes (pathname + search, no hash)
 *   {type: 'hub-embed:event', name, data}   from emit()
 * The parent validates the sender. Messages go to parentOrigin when given (set it whenever a message may carry
 * anything sensitive), otherwise to '*'.
 */
(function (global) {
  'use strict';

  var targetOrigin = '*';

  function post(message) {
    if (global.parent !== global) { global.parent.postMessage(message, targetOrigin); }
  }

  function emit(name, data) {
    post({type: 'hub-embed:event', name: String(name), data: data === undefined ? null : data});
  }

  function sendPath() {
    post({type: 'hub-embed:navigate', path: global.location.pathname + global.location.search});
  }

  function init(options) {
    var opts = options || {};
    var selector = opts.refreshSelector || '[data-hub-embed-refresh]';
    var last = 0;
    if (opts.parentOrigin) { targetOrigin = String(opts.parentOrigin); }

    function sendHeight() {
      var height = document.documentElement.scrollHeight;
      if (height !== last) { last = height; post({type: 'hub-embed:resize', height: height}); }
    }

    if (typeof ResizeObserver === 'function') {
      new ResizeObserver(sendHeight).observe(document.documentElement);
    } else {
      global.addEventListener('resize', sendHeight);
    }
    global.addEventListener('load', sendHeight);
    sendHeight();

    if (opts.navigate !== false) {
      sendPath();
      global.addEventListener('popstate', sendPath);
    }

    document.addEventListener('click', function (event) {
      if (event.target.closest && event.target.closest(selector)) {
        event.preventDefault();
        post({type: 'hub-embed:refresh'});
      }
    });
  }

  global.HubEmbedFrame = {init: init, post: post, emit: emit, navigate: sendPath};
})(window);
