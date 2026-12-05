// hstream in the browser.
//
// The Django server's job is: store the value a component posts, rerun the
// user's script, and send back HTML for htmx to morph in. Here Pyodide runs the
// script in the page instead, and this file stands in for the server.
//
// Components keep emitting exactly the same markup as on the server
// (hx-post="/set_component_value?component_id=..."), so htmx still collects the
// form values, files and hx-vals for us. We only swap out the transport: a
// htmx:before:request listener replaces ctx.fetch for hstream's own routes with
// a function that calls into Python and answers with a synthetic Response. The
// response carries the new HTML plus HX-Retarget/HX-Reswap headers, so htmx
// itself does the innerMorph into #hs-app - no patched or vendored htmx.
(function () {
  "use strict";

  var cfg = window.HSTREAM_CONFIG || {};
  var PYODIDE_URL = cfg.pyodideIndexURL || "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/";
  // yattag is bundled into hstream.zip (it has no wheel on PyPI).
  var BASE_PACKAGES = ["markdown"];
  // hs_rerun is a pseudo-route for a plain rerun (no value to store); it never
  // reaches a server, and the Django app has no such endpoint.
  var ROUTE = /(^|\/)(set_component_value|hs_rerun)(\?|$)/;

  var pyodide = null;
  var runtime = null;
  var userCode = "";
  var ready = null; // Promise that resolves once Python is loaded

  function setStatus(text) {
    var el = document.getElementById("hs-boot-status");
    if (!el) return;
    if (text) {
      el.textContent = text;
      el.hidden = false;
    } else {
      el.hidden = true;
    }
  }

  async function fetchText(url) {
    var res = await fetch(url, { cache: "no-cache" });
    if (!res.ok) throw new Error("Could not load " + url + " (" + res.status + ")");
    return res.text();
  }

  async function boot() {
    setStatus("Loading Python…");
    pyodide = await loadPyodide({ indexURL: PYODIDE_URL });

    // The hstream package (plus vendored yattag) ships as a zip next to this page.
    setStatus("Loading hstream…");
    var zip = await fetch(cfg.packageURL || "hstream.zip");
    if (!zip.ok) throw new Error("Could not load hstream.zip (" + zip.status + ")");
    pyodide.unpackArchive(await zip.arrayBuffer(), "zip", { extractDir: "/home/pyodide" });

    userCode = await fetchText(cfg.appURL || "app.py");

    // Packages Pyodide ships (numpy, pandas, matplotlib, ...) are found from
    // the script's imports; anything else is pulled from PyPI by micropip.
    setStatus("Installing packages…");
    await pyodide.loadPackage("micropip");
    var micropip = pyodide.pyimport("micropip");
    await micropip.install(BASE_PACKAGES.concat(cfg.requirements || []));
    await pyodide.loadPackagesFromImports(userCode);
    if (/matplotlib/.test(userCode)) {
      // No display in a worker-less page; render figures off screen.
      pyodide.runPython("import matplotlib; matplotlib.use('Agg')");
    }

    runtime = pyodide.pyimport("hstream.browser.runtime");
    // execute_user_script reads the script from disk, as on the server.
    pyodide.FS.writeFile(runtime.APP_PATH, userCode);
    setStatus("");
  }

  // Let the browser paint (spinner, disabled inputs) before Python blocks the
  // main thread for the length of the run.
  function nextFrame() {
    return new Promise(function (resolve) {
      requestAnimationFrame(function () { setTimeout(resolve, 0); });
    });
  }

  // The value to store, chosen exactly as views.set_component_value does:
  // an uploaded file, else every checked box of a multiselect (hs_multiple),
  // else new_value from the body, else new_value from the URL.
  // `undefined` means "store nothing" (an empty file input).
  async function postedValue(url, body) {
    var hasBody = body && typeof body.get === "function";
    var value = hasBody ? body.get("new_value") : null;
    if (value instanceof File) {
      if (!value.name) return undefined;
      var bytes = new Uint8Array(await value.arrayBuffer());
      var path = runtime.save_upload(value.name, bytes);
      return path === undefined ? undefined : path;
    }
    if (hasBody && body.has("hs_multiple")) {
      return pyodide.toPy(body.getAll("new_value"));
    }
    if (value !== null) return value;
    return url.searchParams.get("new_value");
  }

  async function handle(action, request) {
    await ready;
    var url = new URL(action, location.href);
    var key = null;
    if (/set_component_value/.test(url.pathname)) {
      key = url.searchParams.get("component_id");
      var value = await postedValue(url, request.body);
      if (key && value !== undefined) runtime.set_component_value(key, value);
    }
    await nextFrame();
    var html = runtime.run_script(runtime.APP_PATH, key);
    return new Response(html, {
      status: 200,
      headers: {
        "Content-Type": "text/html",
        "HX-Retarget": "#hs-app",
        "HX-Reswap": "innerMorph",
      },
    });
  }

  document.addEventListener("htmx:before:request", function (evt) {
    var ctx = evt.detail && evt.detail.ctx;
    if (!ctx || !ROUTE.test(ctx.request.action)) return;
    ctx.fetch = function (action, request) {
      return handle(action, request).catch(function (err) {
        console.error(err);
        return new Response(
          '<article class="hs-error">' + String(err).replace(/</g, "&lt;") + "</article>",
          { status: 200, headers: { "HX-Retarget": "#hs-app", "HX-Reswap": "innerMorph" } }
        );
      });
    };
  });

  // Fetch the script again and rerun it in the running interpreter: keeps
  // Pyodide, installed packages and component values (used by live reload).
  async function reloadScript() {
    await ready;
    userCode = await fetchText(cfg.appURL || "app.py");
    await pyodide.loadPackagesFromImports(userCode);
    pyodide.FS.writeFile(runtime.APP_PATH, userCode);
    return window.hstream.rerun();
  }

  // Exposed for debugging, tests and live reload: hstream.rerun(),
  // hstream.reloadScript(), hstream.pyodide.
  window.hstream = {
    get pyodide() { return pyodide; },
    rerun: function () {
      return htmx.ajax("GET", "hs_rerun", { target: "#hs-app", swap: "innerMorph" });
    },
    reloadScript: reloadScript,
  };

  ready = boot();
  ready.then(window.hstream.rerun, function (err) {
    console.error(err);
    setStatus("Failed to start: " + err.message);
  });
})();
