import os
import sys
from pathlib import Path

import pytest

import hstream
from hstream.context import run_context
from hstream.tree import RenderTree

DJANGO_DIR = Path(hstream.__file__).parent / "django_server"


class Run:
    def __init__(self, tree, session, value):
        self.tree, self.session, self.value = tree, session, value
        self.html = tree.render()


@pytest.fixture
def run():
    """``run(fn, session)``: call ``hs`` code in a fresh render tree."""

    def _run(fn, session=None, trigger=None):
        tree = RenderTree()
        session = {} if session is None else session
        with run_context(tree, session, trigger):
            value = fn()
        return Run(tree, session, value)

    return _run


@pytest.fixture(scope="session")
def django_ready():
    if str(DJANGO_DIR) not in sys.path:
        sys.path.insert(0, str(DJANGO_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "root.settings")
    import django

    django.setup()


@pytest.fixture
def app(django_ready, tmp_path, monkeypatch):
    """``app(source)``: a Django test Client serving that script."""
    from django.test import Client

    monkeypatch.chdir(tmp_path)

    def _app(source: str):
        script = tmp_path / "app.py"
        script.write_text(source)
        monkeypatch.setenv("HS_FILE_TO_RUN", str(script))
        return Client()

    return _app
