/* hub-embed frame side: include in pages rendered INSIDE the iframe. Plain ES2017, no dependencies.
 *
 *   HubEmbedFrame.init({refreshSelector: '[data-hub-embed-refresh]', parentOrigin: 'https://host.example',
 *                       navigate: true, modal: true, modalSelector: '...'})   // options optional
 *   HubEmbedFrame.emit('saved', {id: 42})                             // custom event for the host
 *   HubEmbedFrame.modal(true) / HubEmbedFrame.modal(false)            // a popup the detector does not see
 *
 * Posts to the parent:
 *   {type: 'hub-embed:resize', height}      whenever the document height changes
 *   {type: 'hub-embed:refresh'}             on click of an element matching refreshSelector
 *   {type: 'hub-embed:navigate', path}      on load and on history changes (pathname + search, no hash)
 *   {type: 'hub-embed:event', name, data}   from emit()
 *   {type: 'hub-embed:modal', open, top}    when a modal opens or closes (top: px from the top of the document
 *                                           to the visible box, so the host can scroll it into view)
 * The parent validates the sender. Messages go to parentOrigin when given (set it whenever a message may carry
 * anything sensitive), otherwise to '*'.
 *
 * Why modal messages: the host makes the iframe as tall as its content, so the iframe has no scrolling of its
 * own and its viewport is the whole iframe. A position:fixed popup is placed against that viewport, i.e. at the
 * TOP of the iframe, which is off screen when the parent page is scrolled down. The host scrolls on 'open'.
 */
(function (global) {
  'use strict';

  var DEFAULT_MODAL_SELECTOR = '.modal.show, [aria-modal="true"], dialog[open]';
  var BOX_SELECTOR = '.modal-dialog, .modal-content, [role="document"]';

  var targetOrigin = '*';
  var manualOpen = false;
  var manualTop = null;
  var detect = function () { return null; };
  var sentOpen = false;

  function post(message) {
    if (global.parent !== global) { global.parent.postMessage(message, targetOrigin); }
  }

  function emit(name, data) {
    post({type: 'hub-embed:event', name: String(name), data: data === undefined ? null : data});
  }

  function sendPath() {
    post({type: 'hub-embed:navigate', path: global.location.pathname + global.location.search});
  }

  function shown(el) {
    if (el.hidden) { return false; }
    var style = global.getComputedStyle ? global.getComputedStyle(el) : null;
    return !style || (style.display !== 'none' && style.visibility !== 'hidden');
  }

  function boxTop(el) {
    var box = (el.querySelector && el.querySelector(BOX_SELECTOR)) || el;
    var top = box.getBoundingClientRect().top + (global.scrollY || 0);
    return isFinite(top) && top > 0 ? Math.round(top) : 0;
  }

  function makeDetector(selector) {
    return function () {
      var found = document.querySelectorAll(selector);
      for (var i = 0; i < found.length; i++) {
        if (shown(found[i])) { return found[i]; }
      }
      return document.body && document.body.classList.contains('modal-open') ? document.body : null;
    };
  }

  // Sends hub-embed:modal only when the open state changes.
  function update() {
    var el = detect();
    var open = manualOpen || el !== null;
    if (open === sentOpen) { return; }
    sentOpen = open;
    var message = {type: 'hub-embed:modal', open: open};
    if (open) {
      message.top = manualOpen && manualTop !== null ? manualTop : (el && el !== document.body ? boxTop(el) : 0);
    }
    post(message);
  }

  // Manual API for popups the detector does not see: modal(true, {top: px}) / modal(false).
  function modal(open, options) {
    manualOpen = Boolean(open);
    var top = options && Number(options.top);
    manualTop = manualOpen && isFinite(top) && top > 0 ? Math.round(top) : null;
    if (manualOpen && sentOpen) { sentOpen = false; }   // a new popup over an open one: tell the host again
    update();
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

    if (opts.modal !== false) {
      detect = makeDetector(opts.modalSelector || DEFAULT_MODAL_SELECTOR);
      if (typeof MutationObserver === 'function') {
        new MutationObserver(update).observe(document.documentElement, {
          subtree: true, childList: true, attributes: true,
          attributeFilter: ['class', 'open', 'aria-modal', 'hidden'],
        });
      }
      update();
    }

    document.addEventListener('click', function (event) {
      if (event.target.closest && event.target.closest(selector)) {
        event.preventDefault();
        post({type: 'hub-embed:refresh'});
      }
    });
  }

  global.HubEmbedFrame = {init: init, post: post, emit: emit, navigate: sendPath, modal: modal};
})(window);
