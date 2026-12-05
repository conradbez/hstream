"""The Pyodide runtime and `hstream build`, under plain CPython (T-BROWSER-01..05).

The browser runtime runs scripts through the same ``execute_user_script`` as
the server, with a dict for the session, so it can be checked without a browser.
"""

import subprocess
import sys
import zipfile

import pytest

from hstream.browser import runtime
from hstream.browser.build import build

SCRIPT = """
from hstream import hs
name = hs.text_input("Name", key="name")
hs.markdown(f"Hello {name}")
if hs.button("Go", key="go"):
    hs.markdown("CLICKED")
"""


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runtime, "session", {})

    def _write(source=SCRIPT):
        path = tmp_path / "app.py"
        path.write_text(source)
        return str(path)

    return _write


def test_run_script_renders_and_reads_session(app):
    path = app()
    html = runtime.run_script(path)
    assert 'id="container_for_name"' in html and 'id="hs-content"' in html
    assert "CLICKED" not in html

    runtime.set_component_value("name", "Ada")
    runtime.set_component_value("go", "true")
    html = runtime.run_script(path, trigger="go")
    assert "Hello Ada" in html and "CLICKED" in html

    # Buttons are one-shot, as on the server.
    assert "CLICKED" not in runtime.run_script(path)


def test_reruns_are_identical_and_keys_are_structural(app):
    path = app("from hstream import hs\nhs.text_input('A')\nhs.text_input('B')")
    first = runtime.run_script(path)
    assert runtime.run_script(path) == first
    assert 'id="container_for_hs_main_0"' in first
    assert 'id="container_for_hs_main_1"' in first


def test_errors_keep_partial_output_and_are_escaped(app):
    html = runtime.run_script(
        app("from hstream import hs\nhs.markdown('before')\nraise ValueError('<b>')")
    )
    assert "before" in html
    assert 'class="hs-error"' in html
    assert "ValueError: &lt;b&gt;" in html and "line 3" in html


def test_multiselect_list_and_upload_round_trip(app, tmp_path):
    path = app(
        "from hstream import hs\n"
        "picked = hs.multiselect(['a', 'b'], key='m')\n"
        "f = hs.file_upload('F', key='f')\n"
        "hs.markdown(f'PICKED={picked} FILE={open(f).read() if f else None}')\n"
    )
    runtime.set_component_value("m", ["b"])
    saved = runtime.save_upload("../../evil.txt", b"hi")
    # Same per-session folder rule as the server: the name can't escape it.
    assert saved.startswith("tmp/") and saved.endswith("/evil.txt")
    assert (tmp_path / saved).read_bytes() == b"hi"
    runtime.set_component_value("f", saved)
    assert "PICKED=['b'] FILE=hi" in runtime.run_script(path)


def test_runtime_imports_without_django():
    code = (
        "import sys, builtins\n"
        "real = builtins.__import__\n"
        "def guard(name, *a, **k):\n"
        "    if name.split('.')[0] == 'django': raise ImportError(name)\n"
        "    return real(name, *a, **k)\n"
        "builtins.__import__ = guard\n"
        "import hstream.browser.runtime\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_build_writes_static_site(tmp_path):
    script = tmp_path / "my_app.py"
    script.write_text(SCRIPT)
    out = build(script, tmp_path / "dist", requirements=["humanize"])

    page = (out / "index.html").read_text()
    assert "<title>my_app</title>" in page
    assert 'id="hs-app"' in page and "hs-boot-status" in page
    assert '"requirements": ["humanize"]' in page
    assert page.index("pyodide.js") < page.index("hstream_browser.js")
    assert (out / "app.py").read_text() == SCRIPT
    assert (out / "hstream_browser.js").exists()

    names = zipfile.ZipFile(out / "hstream.zip").namelist()
    assert "hstream/browser/runtime.py" in names
    assert "hstream/runner.py" in names
    assert "hstream/templates/format_html.html" in names
    assert "yattag/__init__.py" in names  # vendored: no wheel on PyPI
    assert not any("django_server" in n for n in names)


def test_build_single_file_is_self_contained(tmp_path):
    import base64
    import io
    import re

    from hstream.browser.build import build_single_file

    script = tmp_path / "my_app.py"
    script.write_text(SCRIPT)
    page = build_single_file(script, requirements=["humanize"])

    assert "<title>my_app</title>" in page and "hs-boot-status" in page
    assert '"requirements": ["humanize"]' in page
    # The loader is inlined, not fetched from a file next to the page.
    assert 'src="hstream_browser.js"' not in page and "loadPyodide(" in page
    assert page.index("pyodide.js") < page.index("loadPyodide(")

    def embedded(key):
        url = re.search(rf'"{key}": "data:[^;]+;base64,([^"]+)"', page).group(1)
        return base64.b64decode(url)

    assert embedded("appURL").decode() == SCRIPT
    names = zipfile.ZipFile(io.BytesIO(embedded("packageURL"))).namelist()
    assert "hstream/browser/runtime.py" in names and "yattag/__init__.py" in names
    assert not any("django_server" in n for n in names)


def test_requirements_txt_is_read_for_micropip(tmp_path):
    from hstream.browser.build import collect_requirements

    script = tmp_path / "app.py"
    script.write_text(SCRIPT)
    (tmp_path / "requirements.txt").write_text(
        "# deps\nhstream>=0.7\nhumanize>=4.0  # nice numbers\nDjango==5.0\n"
        "-e ./local\n--index-url https://example.invalid\npandas\nyattag\n"
    )

    # Picked up automatically from next to the script; hstream's deps skipped.
    packages, files = collect_requirements(script)
    assert packages == ["humanize>=4.0", "pandas"]
    assert files == [str(tmp_path / "requirements.txt")]

    # An explicit -r file replaces the sibling one; names and files mix.
    other = tmp_path / "browser.txt"
    other.write_text("regex\n")
    packages, files = collect_requirements(script, ["attrs", str(other), "attrs"])
    assert packages == ["attrs", "regex"] and files == [str(other)]

    assert collect_requirements(tmp_path / "missing_dir" / "app.py") == ([], [])


def test_serve_live_reloads_the_script(tmp_path):
    import http.server
    import os
    import threading
    import urllib.request

    from hstream.browser.build import VERSION_PATH, make_handler

    script = tmp_path / "app.py"
    script.write_text(SCRIPT)
    out = build(script, tmp_path / "dist")
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(out, script))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def get(path):
        return urllib.request.urlopen(base + path).read().decode()

    try:
        assert VERSION_PATH in get("/") and "reloadScript" in get("/")
        assert VERSION_PATH not in (out / "index.html").read_text()  # dist stays clean
        before = get(VERSION_PATH)

        script.write_text("EDITED = True\n")
        os.utime(script, ns=(1, int(before) + 1_000_000_000))
        assert get("/app.py") == "EDITED = True\n"  # the source, not the copy
        assert get(VERSION_PATH) != before
        assert get("/hstream_browser.js")  # other files still served from dist
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_package_zip_bundles_installed_plugins(monkeypatch):
    import io
    import json
    import zipfile

    from hstream.browser import build as build_mod

    monkeypatch.setattr(build_mod, "plugin_modules", lambda: ["yattag.simpledoc"])
    buffer = io.BytesIO()
    build_mod.build_package_zip(buffer)
    zf = zipfile.ZipFile(buffer)
    assert json.loads(zf.read("hstream/browser/bundled_plugins.json")) == [
        "yattag.simpledoc"
    ]
    assert "yattag/simpledoc.py" in zf.namelist()


def test_plugin_modules_respects_disable_env(monkeypatch):
    from hstream.browser.build import plugin_modules

    monkeypatch.setenv("HSTREAM_DISABLE_PLUGINS", "1")
    assert plugin_modules() == []


def test_runtime_imports_bundled_plugins(tmp_path, monkeypatch):
    import json

    from hstream.browser import runtime

    (tmp_path / "my_bundled_plugin.py").write_text("LOADED = True\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    listing = tmp_path / "bundled_plugins.json"
    listing.write_text(json.dumps(["my_bundled_plugin"]))
    monkeypatch.setattr(runtime, "__file__", str(tmp_path / "runtime.py"))
    runtime._import_bundled_plugins()
    import sys

    assert sys.modules["my_bundled_plugin"].LOADED
