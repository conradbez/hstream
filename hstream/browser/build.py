"""Build a static, server-less hstream app that runs in the browser via Pyodide.

Output layout (everything is static, host it anywhere - GitHub Pages, S3, ...)::

    dist/
      index.html           the server's page shell plus pyodide
      hstream_browser.js   boots Pyodide and stands in for the Django views
      hstream.zip          the hstream package (minus the Django server),
                           plus installed hstream.components plugins
      app.py               the user's script

``build_single_file`` makes one self-contained ``.html`` instead: the loader is
inlined and the script and package zip are embedded as base64 ``data:`` URLs
(Pyodide itself still loads from its CDN).
"""

import base64
import http.server
import importlib
import io
import json
import os
import re
import shutil
import zipfile
from pathlib import Path
from typing import BinaryIO, Iterable, Union

import hstream
from hstream.template import render_page

PYODIDE_INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/"
HERE = Path(__file__).parent
PACKAGE_DIR = Path(hstream.__file__).parent
BOOT_STATUS_HTML = '<p id="hs-boot-status" aria-busy="true">Loading…</p>'
# The server half of hstream is meaningless in the browser.
EXCLUDE_DIRS = {"django_server", "__pycache__"}


def _package_files() -> Iterable[Path]:
    for path in sorted(PACKAGE_DIR.rglob("*")):
        rel = path.relative_to(PACKAGE_DIR)
        if any(part in EXCLUDE_DIRS for part in rel.parts) or not path.is_file():
            continue
        if path.suffix in {".py", ".html", ".js"}:
            yield path


# Pure-python dependencies bundled into the zip instead of installed by
# micropip: yattag only publishes an sdist on PyPI, which micropip can't use.
VENDORED = ("yattag",)


def plugin_modules() -> list:
    """Modules of the installed ``hstream.components`` plugins (``hs.wa``...).

    Pyodide has no package metadata, so entry points can't be found there:
    the build bundles these modules and the runtime imports them by name.
    """
    from importlib.metadata import entry_points

    from hstream.plugins import ENTRY_POINT_GROUP

    if os.environ.get("HSTREAM_DISABLE_PLUGINS"):
        return []
    modules = [
        ep.value.split(":")[0].strip() for ep in entry_points(group=ENTRY_POINT_GROUP)
    ]
    return list(dict.fromkeys(modules))


def _plugin_files(module_name: str) -> Iterable[tuple]:
    """``(path, name in zip)`` for a plugin's whole top-level package."""
    top = importlib.import_module(module_name.split(".")[0])
    origin = Path(top.__file__)
    if origin.name != "__init__.py":  # a single-module plugin
        yield origin, Path(origin.name)
        return
    pkg_dir = origin.parent
    for path in sorted(pkg_dir.rglob("*")):
        rel = path.relative_to(pkg_dir)
        if path.is_file() and "__pycache__" not in rel.parts:
            yield path, Path(pkg_dir.name) / rel


def build_package_zip(dest: Union[Path, BinaryIO]) -> None:
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in _package_files():
            zf.write(path, Path("hstream") / path.relative_to(PACKAGE_DIR))
        for name in VENDORED:
            pkg_dir = Path(importlib.import_module(name).__file__).parent
            for path in sorted(pkg_dir.rglob("*.py")):
                zf.write(path, Path(name) / path.relative_to(pkg_dir))
        modules = plugin_modules()
        written = set(zf.namelist())
        for module in modules:
            for path, arcname in _plugin_files(module):
                if arcname.as_posix() not in written:  # e.g. vendored already
                    written.add(arcname.as_posix())
                    zf.write(path, arcname)
        zf.writestr("hstream/browser/bundled_plugins.json", json.dumps(modules))


# hstream's own dependencies: the browser build bundles or doesn't need them
# (yattag has no wheel, so micropip would fail on it).
SKIP_REQUIREMENTS = {"hstream", "django", "yattag", "click", "markdown"}


def read_requirements(path: Path) -> list:
    """Package specifiers from a pip requirements file, for micropip.

    Skips comments, pip options (``-e``, ``--index-url``, nested ``-r``) and
    hstream's own dependencies.
    """
    packages = []
    for line in Path(path).read_text().splitlines():
        line = line.split(" #", 1)[0].strip()
        if not line or line.startswith(("#", "-")):
            continue
        name = re.split(r"[\s<>=!~;\[@]", line, maxsplit=1)[0].lower().replace("_", "-")
        if name not in SKIP_REQUIREMENTS:
            packages.append(line)
    return packages


def collect_requirements(script: Path, requirements: Iterable[str] = ()) -> tuple:
    """Expand ``-r`` values and pick up ``requirements.txt`` next to the script.

    Returns ``(packages, files_read)``. A ``-r`` value that is an existing
    ``.txt`` file is read like pip's ``-r``; anything else is a package name.
    """
    packages, files = [], []
    explicit_files = [
        r for r in requirements if r.endswith(".txt") and Path(r).is_file()
    ]
    sibling = Path(script).parent / "requirements.txt"
    if not explicit_files and sibling.is_file():
        explicit_files = [str(sibling)]
    for item in list(requirements) + [
        f for f in explicit_files if f not in requirements
    ]:
        if item in explicit_files:
            packages += read_requirements(Path(item))
            files.append(item)
        else:
            packages.append(item)
    # Keep the first mention of each package.
    return list(dict.fromkeys(packages)), files


def build(
    script: Path,
    out_dir: Path = Path("dist"),
    requirements: Iterable[str] = (),
    title: str = None,
    pyodide_index_url: str = PYODIDE_INDEX_URL,
) -> Path:
    script = Path(script)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    config = {"appURL": "app.py", "packageURL": "hstream.zip"}
    page = _page(
        script,
        config,
        '<script src="hstream_browser.js"></script>',
        requirements,
        title,
        pyodide_index_url,
    )
    (out_dir / "index.html").write_text(page)
    shutil.copy2(HERE / "hstream_browser.js", out_dir / "hstream_browser.js")
    shutil.copy2(script, out_dir / "app.py")
    build_package_zip(out_dir / "hstream.zip")
    return out_dir


def build_single_file(
    script: Path,
    requirements: Iterable[str] = (),
    title: str = None,
    pyodide_index_url: str = PYODIDE_INDEX_URL,
) -> str:
    """One self-contained HTML page: open it from disk, email it, paste it."""
    script = Path(script)
    package = io.BytesIO()
    build_package_zip(package)
    config = {
        "appURL": _data_url("text/x-python", script.read_bytes()),
        "packageURL": _data_url("application/zip", package.getvalue()),
    }
    loader = (HERE / "hstream_browser.js").read_text()
    if "</script" in loader.lower():
        raise RuntimeError("hstream_browser.js can't be inlined: it contains </script")
    return _page(
        script,
        config,
        f"<script>\n{loader}</script>",
        requirements,
        title,
        pyodide_index_url,
    )


def _data_url(mime: str, data: bytes) -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _page(script, config, loader_tag, requirements, title, pyodide_index_url) -> str:
    """The same shell `hstream run` serves, plus Pyodide and the loader.

    ``#hs-app`` starts with a loading line that the first run replaces.
    """
    config = {
        **config,
        "pyodideIndexURL": pyodide_index_url,
        "requirements": list(requirements),
    }
    page = render_page(BOOT_STATUS_HTML, title=title or script.stem)
    boot = (
        f'<script src="{pyodide_index_url}pyodide.js"></script>\n'
        "<script>window.HSTREAM_CONFIG = "
        + json.dumps(config).replace("</", "<\\/")
        + ";</script>\n"
        + loader_tag
        + "\n"
    )
    return page.replace("</body>", boot + "</body>", 1)


def copy_to_clipboard(text: str) -> str:
    """Copy ``text`` with the platform's clipboard tool; returns the tool's name."""
    import subprocess
    import sys

    if sys.platform == "darwin":
        commands = [["pbcopy"]]
    elif sys.platform == "win32":
        commands = [["clip"]]
    else:
        commands = [["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"]]
    for command in commands:
        if shutil.which(command[0]):
            subprocess.run(command, input=text.encode("utf-8"), check=True)
            return command[0]
    tools = ", ".join(c[0] for c in commands)
    raise RuntimeError(f"No clipboard tool found (tried {tools}).")


VERSION_PATH = "/__hstream_version"

# Added to index.html only while `hstream build --serve` serves it: polls the
# script's modification time and reruns the new script in place when it changes.
LIVE_RELOAD_JS = (
    """<script>
(function () {
  var seen = null;
  setInterval(async function () {
    try {
      var res = await fetch("%s", { cache: "no-store" });
      var version = await res.text();
      if (seen !== null && version !== seen) window.hstream.reloadScript();
      seen = version;
    } catch (e) { /* server restarting: try again next tick */ }
  }, 1000);
})();
</script>
"""
    % VERSION_PATH
)


def make_handler(directory: Path, script: Path = None):
    """A static file handler for ``directory``.

    With ``script``, ``/app.py`` is served from that file (not the copy in
    ``directory``), ``VERSION_PATH`` returns its modification time and
    ``index.html`` gets ``LIVE_RELOAD_JS``: edits show up without rebuilding.
    """

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, *args):
            if not self.path.startswith(VERSION_PATH):  # polled every second
                super().log_message(*args)

        def _send(self, body: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if script is not None:
                if path == VERSION_PATH:
                    return self._send(
                        str(Path(script).stat().st_mtime_ns).encode(), "text/plain"
                    )
                if path == "/app.py":
                    return self._send(Path(script).read_bytes(), "text/x-python")
                if path in ("/", "/index.html"):
                    page = (Path(directory) / "index.html").read_text()
                    page = page.replace("</body>", LIVE_RELOAD_JS + "</body>", 1)
                    return self._send(page.encode(), "text/html; charset=utf-8")
            return super().do_GET()

    return Handler


def serve(directory: Path, port: int = 8000, script: Path = None) -> None:
    """Serve a build; with ``script``, live-reload edits to it."""
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    handler = make_handler(directory, script)
    with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
        print(f"Serving {directory} at http://{host}:{port}/", flush=True)
        if script is not None:
            print(f"Live reload: edits to {script} rerun in the open page.", flush=True)
        httpd.serve_forever()
