// hstream-3d: turn a click/tap on a 3D viewer into an `hs-pick` event.
//
// A viewer rendered with pickable=True carries the `hs-pick` attribute and
// `hx-trigger="hs-pick"`; htmx posts JSON.stringify(event.detail) as its new
// value. Drags (orbiting the camera) and clicks that miss the model send
// nothing, and neither does a click on an annotation.
(function () {
  if (window.hsPick3d) return;
  window.hsPick3d = true;

  function send(elt, detail) {
    elt.dispatchEvent(new CustomEvent('hs-pick', { detail: detail }));
  }

  function round(v) { return Math.round(v * 1e5) / 1e5; }
  function vec3(v) { return v ? [round(v.x), round(v.y), round(v.z)] : null; }
  function screen(elt, clientX, clientY) {
    var r = elt.getBoundingClientRect();
    return [Math.round(clientX - r.left), Math.round(clientY - r.top)];
  }

  // <model-viewer>: positionAndNormalFromPoint on a click that wasn't a drag.
  var down = null;
  document.addEventListener('pointerdown', function (e) {
    down = [e.clientX, e.clientY];
  }, true);
  document.addEventListener('click', function (e) {
    var mv = e.target.closest && e.target.closest('model-viewer[hs-pick]');
    if (!mv || e.target.closest('[slot^="hotspot"]')) return;
    if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
    var hit = mv.positionAndNormalFromPoint(e.clientX, e.clientY);
    if (!hit) return;
    var material = mv.materialFromPoint && mv.materialFromPoint(e.clientX, e.clientY);
    send(mv, {
      viewer: 'model-viewer',
      point: vec3(hit.position),
      normal: vec3(hit.normal),
      uv: hit.uv ? [round(hit.uv.u), round(hit.uv.v)] : null,
      material: material ? material.name : null,
      surface: mv.surfaceFromPoint(e.clientX, e.clientY),
      screen: screen(mv, e.clientX, e.clientY)
    });
  });

  // <babylon-viewer>: the scene's POINTERTAP (a click/tap, not an orbit drag).
  var POINTERTAP = 0x20;

  function hookBabylon(elt) {
    var details;
    try { details = elt.viewerDetails; } catch (err) { return; }
    if (!details || !details.scene || details.scene.hsPick) return;
    details.scene.hsPick = true;
    var scene = details.scene;
    scene.onPointerObservable.add(function (info) {
      if (info.type !== POINTERTAP || !elt.hasAttribute('hs-pick')) return;
      // The viewer skips picking on pointer events (and leaves Ray out of its
      // bundle); viewerDetails.pick loads it and refreshes animated meshes.
      var event = info.event || {};
      elt.viewerDetails.pick(scene.pointerX, scene.pointerY).then(function (pick) {
        if (!pick || !pick.hit || !pick.pickedPoint) return;
        sendBabylonPick(elt, pick, event);
      });
    });
  }

  function sendBabylonPick(elt, pick, event) {
    var mesh = pick.pickedMesh;
    var model = elt.viewerDetails.model;
    var surface = null;
    // A static mesh gets an exact world-space pin (point + normal). Only an
    // animated one (skinned or morphing) needs a surface reference to follow.
    var animated = mesh && (mesh.skeleton || mesh.morphTargetManager);
    if (animated && model && pick.faceId >= 0 && mesh.getIndices) {
      var indices = mesh.getIndices();
      var i = pick.faceId * 3;
      if (indices && indices.length > i + 2) {
        surface = {
          type: 'surface',
          meshIndex: model.assetContainer.meshes.indexOf(mesh),
          pointIndex: [indices[i], indices[i + 1], indices[i + 2]],
          // Babylon weights the triangle's corners (bu, bv, 1 - bu - bv).
          barycentric: [round(pick.bu), round(pick.bv), round(1 - pick.bu - pick.bv)]
        };
      }
    }
    var uv = pick.getTextureCoordinates && pick.getTextureCoordinates();
    send(elt, {
      viewer: 'babylon',
      point: vec3(pick.pickedPoint),
      normal: vec3(pick.getNormal(true)),
      uv: uv ? [round(uv.x), round(uv.y)] : null,
      mesh: mesh ? mesh.name : null,
      material: mesh && mesh.material ? mesh.material.name : null,
      face: pick.faceId,
      surface: surface,
      screen: screen(elt, event.clientX || 0, event.clientY || 0)
    });
  }

  function hookAll() {
    document.querySelectorAll('babylon-viewer').forEach(hookBabylon);
  }
  // viewerready doesn't need to bubble: the capture phase still passes here.
  document.addEventListener('viewerready', function (e) { hookBabylon(e.target); }, true);
  document.addEventListener('htmx:after:swap', hookAll);
  hookAll();
})();
