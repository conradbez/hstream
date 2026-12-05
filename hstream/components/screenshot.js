// hs.screenshot: draws the target element, then posts the PNG through the
// component's hidden file input, exactly as if the user had uploaded it.
//
// Some elements can't be drawn from the DOM (a WebGL canvas reads back blank
// unless it kept its drawing buffer). A component package registers a stand-in
// for them, before or after this script runs:
//
//   (window.hsScreenshotStills = window.hsScreenshotStills || []).push({
//     selector: 'my-viewer',
//     still: function (element, scale) { return Promise<PNG data URL | null>; }
//   });
//
// Each matching element is replaced by its still in the captured copy.
window.hsScreenshotStills = window.hsScreenshotStills || [];
window.hsScreenshot = window.hsScreenshot || function (button) {
  var box = button.closest('[data-hs-screenshot]');
  var input = box.querySelector('input[type=file]');
  var target = document.querySelector(box.dataset.hsScreenshot);
  if (!target) { console.error('hs.screenshot: no element matches', box.dataset.hsScreenshot); return; }
  button.setAttribute('aria-busy', 'true');
  var hooks = window.hsScreenshotStills;
  var selector = hooks.map(function (hook) { return hook.selector; }).join(', ');
  var scale = window.devicePixelRatio || 1;
  function matching(root) {
    if (!selector) return [];
    return root.matches && root.matches(selector) ? [root] : Array.from(root.querySelectorAll(selector));
  }
  function still(element) {
    var hook = hooks.find(function (h) { return element.matches(h.selector); });
    return Promise.resolve().then(function () { return hook.still(element, scale); })
      .catch(function (error) { console.error('hs.screenshot: still failed', error); return null; });
  }
  var originals = matching(target);
  var background = getComputedStyle(document.body).backgroundColor;
  // Screenshot components are left out, so don't leave their space blank.
  var skipped = 0;
  target.querySelectorAll('[data-hs-screenshot]').forEach(function (el) {
    var style = getComputedStyle(el);
    skipped += el.getBoundingClientRect().height + parseFloat(style.marginTop) + parseFloat(style.marginBottom);
  });
  Promise.all(originals.map(still)).then(function (stills) { return modernScreenshot.domToBlob(target, {
    height: Math.max(1, target.getBoundingClientRect().height - skipped),
    scale: scale,
    backgroundColor: background,
    filter: function (node) { return !(node.dataset && node.dataset.hsScreenshot !== undefined); },
    onCloneNode: function (root) {
      matching(root).forEach(function (clone, i) {
        if (!stills[i]) return;
        var rect = originals[i].getBoundingClientRect();
        var img = document.createElement('img');
        img.src = stills[i];
        img.style.cssText = 'display:block;width:' + rect.width + 'px;height:' + rect.height + 'px';
        if (clone === root) { clone.replaceChildren(img); } else { clone.replaceWith(img); }
      });
    }
  }); }).then(function (blob) {
    var files = new DataTransfer();
    files.items.add(new File([blob], input.dataset.filename, {type: 'image/png'}));
    input.files = files.files;
    input.dispatchEvent(new Event('hs-screenshot'));
  }).catch(function (error) {
    console.error('hs.screenshot failed', error);
  }).finally(function () { button.removeAttribute('aria-busy'); });
};
