"""Tests for the Pyodide runtime and static build, run under plain CPython.

The browser runtime is pure Python, so its behaviour (state, reruns, keys,
errors) can be checked without a browser.
"""

import zipfile

import pytest

from hstream.browser import runtime
from hstream.browser.build import build


@pytest.fixture(autouse=True)
def fresh_session():
    runtime.session.clear()
    yield
    runtime.session.clear()


SCRIPT = """
from hstream import hs
name = hs.text_input("Name", key="name")
hs.markdown(f"Hello {name}")
if hs.button("Go", key="go"):
    hs.markdown("CLICKED")
"""


def test_run_script_renders_and_reads_session():
    html = runtime.run_script(SCRIPT)
    assert 'id="container_for_name"' in html
    assert "CLICKED" not in html

    runtime.set_component_value("name", "Ada")
    runtime.set_component_value("go", "true")
    html = runtime.run_script(SCRIPT)
    assert "Hello Ada" in html
    assert "CLICKED" in html

    # Buttons reset themselves after one run, as on the server.
    assert "CLICKED" not in runtime.run_script(SCRIPT)


def test_reruns_do_not_accumulate_ghost_elements():
    first = runtime.run_script(SCRIPT)
    assert runtime.run_script(SCRIPT) == first


def test_auto_keys_come_from_user_file_lines():
    html = runtime.run_script("from hstream import hs\nhs.text_input('A')")
    assert "container_for_HSSTREAMUSERFILELINE1" in html


def test_errors_keep_partial_output_and_are_escaped():
    html = runtime.run_script(
        "from hstream import hs\nhs.markdown('before')\nraise ValueError('<b>')"
    )
    assert "before" in html
    assert "ValueError" in html and "&lt;b&gt;" in html


def test_missing_hs_import_is_reported():
    assert "does not import hs" in runtime.run_script("x = 1")


def test_save_upload_stays_in_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert runtime.save_upload("../../evil.txt", b"hi") == "evil.txt"
    assert (tmp_path / "tmp" / "evil.txt").read_bytes() == b"hi"


def test_build_writes_static_site(tmp_path):
    app = tmp_path / "my_app.py"
    app.write_text(SCRIPT)
    out = build(app, tmp_path / "dist", requirements=["humanize"])

    page = (out / "index.html").read_text()
    assert "<title>my_app</title>" in page
    assert '"requirements": ["humanize"]' in page
    assert "{config_json}" not in page
    assert (out / "app.py").read_text() == SCRIPT
    assert (out / "hstream_browser.js").exists()

    names = zipfile.ZipFile(out / "hstream.zip").namelist()
    assert "hstream/browser/runtime.py" in names
    assert "hstream/templates/error_html.html" in names
    assert "yattag/__init__.py" in names  # vendored: no wheel on PyPI
    assert not any("django_server" in n for n in names)
