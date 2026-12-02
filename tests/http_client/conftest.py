"""In-process Django: the real views and session middleware, no server."""

import os
import re
import sys
from html import unescape
from pathlib import Path

import pytest

import hstream

DJANGO_DIR = Path(hstream.__file__).parent / "django_server"


@pytest.fixture(scope="session")
def django_ready(tmp_path_factory):
    if str(DJANGO_DIR) not in sys.path:
        sys.path.insert(0, str(DJANGO_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "root.settings")

    import django
    from django.conf import settings
    from django.core.management import call_command

    # Sessions go to a throwaway file DB (a file, so threads share it).
    settings.DATABASES["default"]["NAME"] = str(
        tmp_path_factory.mktemp("db") / "db.sqlite3"
    )
    django.setup()
    call_command("migrate", verbosity=0)


@pytest.fixture
def app(django_ready, tmp_path, monkeypatch):
    """``app(source)`` writes the script, points HStream at it and returns a Client."""
    from django.test import Client

    monkeypatch.chdir(tmp_path)  # uploads land in tmp_path/tmp

    def _app(source: str, filename: str = "app.py"):
        script = tmp_path / filename
        script.write_text(source)
        monkeypatch.setenv("HS_FILE_TO_RUN", str(script))
        return Client()

    return _app


def post_targets(html: str):
    """Every ``hx-post`` URL in the page, in document order - what an agent reads."""
    return [unescape(url) for url in re.findall(r'hx-post="([^"]+)"', html)]


def content(html: str) -> str:
    return html.split('id="hs-content">', 1)[1]


def nav(html: str) -> str:
    return html.split('<div id="hs-nav">', 1)[1].split("</div></nav><main", 1)[0]
