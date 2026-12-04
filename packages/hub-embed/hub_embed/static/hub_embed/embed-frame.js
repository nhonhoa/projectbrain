/* hub-embed frame side: include in pages rendered INSIDE the iframe. Plain ES2017, no dependencies.
 *
 *   HubEmbedFrame.init({refreshSelector: '[data-hub-embed-refresh]'})   // options optional
 *
 * Posts {type: 'hub-embed:resize', height} to the parent whenever the document height changes, and wires
 * elements matching refreshSelector to post {type: 'hub-embed:refresh'}. The parent validates the sender.
 */
(function (global) {
  'use strict';

  function post(message) {
    if (global.parent !== global) { global.parent.postMessage(message, '*'); }
  }

  function init(options) {
    var opts = options || {};
    var selector = opts.refreshSelector || '[data-hub-embed-refresh]';
    var last = 0;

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

    document.addEventListener('click', function (event) {
      if (event.target.closest && event.target.closest(selector)) {
        event.preventDefault();
        post({type: 'hub-embed:refresh'});
      }
    });
  }

  global.HubEmbedFrame = {init: init, post: post};
})(window);
