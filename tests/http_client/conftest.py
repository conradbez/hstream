"""In-process Django: the real views and middleware, no server."""

import os
import re
import sys
from html import unescape
from pathlib import Path

import pytest

import hstream

DJANGO_DIR = Path(hstream.__file__).parent / "django_server"


@pytest.fixture(scope="session")
def django_ready():
    if str(DJANGO_DIR) not in sys.path:
        sys.path.insert(0, str(DJANGO_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "root.settings")

    import django

    django.setup()


STATE_TOKEN = re.compile(r'name="hs_state" value="([^"]*)"')


def state_token(html: str) -> str:
    """The signed state from a response: what every POST sends back."""
    return unescape(STATE_TOKEN.search(html).group(1))


@pytest.fixture
def app(django_ready, tmp_path, monkeypatch):
    """``app(source)`` writes the script, points HStream at it and returns a client.

    The client acts like one browser tab (or an agent): it keeps the
    ``hs_state`` token of the last response and posts it back.
    """
    from django.test import Client

    class TabClient(Client):
        token = None

        def _keep(self, response):
            match = STATE_TOKEN.search(response.content.decode(errors="replace"))
            if match:
                self.token = unescape(match.group(1))
            return response

        def get(self, *args, **kwargs):
            return self._keep(super().get(*args, **kwargs))

        def post(self, path, data=None, *args, **kwargs):
            data = dict(data or {})
            if self.token is not None:
                data.setdefault("hs_state", self.token)
            return self._keep(super().post(path, data, *args, **kwargs))

    monkeypatch.chdir(tmp_path)  # uploads land in tmp_path/tmp

    def _app(source: str, filename: str = "app.py"):
        script = tmp_path / filename
        script.write_text(source)
        monkeypatch.setenv("HS_FILE_TO_RUN", str(script))
        return TabClient()

    return _app


def post_targets(html: str):
    """Every ``hx-post`` URL in the page, in document order - what an agent reads."""
    return [unescape(url) for url in re.findall(r'hx-post="([^"]+)"', html)]


def content(html: str) -> str:
    return html.split('id="hs-content">', 1)[1]


def nav(html: str) -> str:
    """The first ``<nav>`` element rendered by ``hs.nav`` ("" if there is none)."""
    match = re.search(r"<nav>.*?</nav>", html, re.S)
    return match.group(0) if match else ""
