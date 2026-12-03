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
    html = runtime.run_script(path)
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
