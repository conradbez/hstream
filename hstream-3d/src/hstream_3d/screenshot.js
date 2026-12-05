// hs.screenshot support: a WebGL canvas reads back blank unless it kept its
// drawing buffer, so each viewer renders a still of itself, and the pins (its
// children, drawn over the canvas) are painted on top where they are on screen.
(function () {
  function render(viewer) {
    try {
      if (viewer.toDataURL) return viewer.toDataURL('image/png');  // model-viewer
      var scene = viewer.viewerDetails && viewer.viewerDetails.scene;  // babylon
      if (scene) { scene.render(); return scene.getEngine().getRenderingCanvas().toDataURL('image/png'); }
    } catch (e) {}
    return null;
  }
  function load(src) {
    return new Promise(function (resolve, reject) {
      var img = new Image(); img.onload = function () { resolve(img); }; img.onerror = reject; img.src = src;
    });
  }
  async function still(viewer, scale) {
    var src = render(viewer);
    if (!src) return null;
    var box = viewer.getBoundingClientRect();
    var canvas = document.createElement('canvas');
    canvas.width = box.width * scale; canvas.height = box.height * scale;
    var ctx = canvas.getContext('2d');
    ctx.drawImage(await load(src), 0, 0, canvas.width, canvas.height);
    for (var pin of viewer.children) {
      var shown = pin.getBoundingClientRect().width ? pin : pin.firstElementChild;
      if (!shown) continue;
      var r = shown.getBoundingClientRect();
      if (!r.width || getComputedStyle(shown).visibility === 'hidden') continue;
      // The pin, then any part of it laid out outside its box (a label
      // beside a dot), each drawn where it is on screen.
      var parts = [shown].concat(Array.from(shown.querySelectorAll('*')).filter(function (el) {
        var c = el.getBoundingClientRect();
        return c.width && (c.left < r.left || c.right > r.right || c.top < r.top || c.bottom > r.bottom);
      }));
      for (var part of parts) {
        var at = part.getBoundingClientRect();
        try {
          var drawn = await modernScreenshot.domToCanvas(part, {
            scale: scale, width: at.width, height: at.height,
            style: {position: 'static', transform: 'none', margin: '0', left: 'auto', top: 'auto'},
            filter: part === shown ? function (el) { return parts.indexOf(el) < 1; } : null
          });
          ctx.drawImage(drawn, (at.left - box.left) * scale, (at.top - box.top) * scale);
        } catch (e) {}
      }
    }
    return canvas.toDataURL('image/png');
  }
  var SELECTOR = 'model-viewer, babylon-viewer';
  var hooks = window.hsScreenshotStills = window.hsScreenshotStills || [];
  if (!hooks.some(function (hook) { return hook.selector === SELECTOR; })) {
    hooks.push({selector: SELECTOR, still: still});
  }
})();
