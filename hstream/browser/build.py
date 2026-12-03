"""Build a static, server-less hstream app that runs in the browser via Pyodide.

Output layout (everything is static, host it anywhere - GitHub Pages, S3, ...)::

    dist/
      index.html           the server's page shell plus pyodide
      hstream_browser.js   boots Pyodide and stands in for the Django views
      hstream.zip          the hstream package (minus the Django server)
      app.py               the user's script
"""

import functools
import http.server
import importlib
import json
import os
import shutil
import zipfile
from pathlib import Path
from typing import Iterable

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
        if path.suffix in {".py", ".html"}:
            yield path


# Pure-python dependencies bundled into the zip instead of installed by
# micropip: yattag only publishes an sdist on PyPI, which micropip can't use.
VENDORED = ("yattag",)


def build_package_zip(dest: Path) -> None:
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in _package_files():
            zf.write(path, Path("hstream") / path.relative_to(PACKAGE_DIR))
        for name in VENDORED:
            pkg_dir = Path(importlib.import_module(name).__file__).parent
            for path in sorted(pkg_dir.rglob("*.py")):
                zf.write(path, Path(name) / path.relative_to(pkg_dir))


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

    config = {
        "appURL": "app.py",
        "packageURL": "hstream.zip",
        "pyodideIndexURL": pyodide_index_url,
        "requirements": list(requirements),
    }
    # Same shell as `hstream run` serves; #hs-app starts with a loading line
    # that the first run replaces.
    page = render_page(BOOT_STATUS_HTML, title=title or script.stem)
    boot = (
        f'<script src="{pyodide_index_url}pyodide.js"></script>\n'
        "<script>window.HSTREAM_CONFIG = "
        + json.dumps(config).replace("</", "<\\/")
        + ";</script>\n"
        '<script src="hstream_browser.js"></script>\n'
    )
    page = page.replace("</body>", boot + "</body>", 1)

    (out_dir / "index.html").write_text(page)
    shutil.copy2(HERE / "hstream_browser.js", out_dir / "hstream_browser.js")
    shutil.copy2(script, out_dir / "app.py")
    build_package_zip(out_dir / "hstream.zip")
    return out_dir


def serve(directory: Path, port: int = 8000) -> None:
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(directory)
    )
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    with http.server.ThreadingHTTPServer((host, port), handler) as httpd:
        print(f"Serving {directory} at http://{host}:{port}/")
        httpd.serve_forever()
