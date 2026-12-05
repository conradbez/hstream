"""In-browser (Pyodide) runtime for hstream.

The browser counterpart of ``hstream/django_server/hs/views.py``: the
JavaScript side (``hstream_browser.js``) writes the user's script to
``APP_PATH`` in Pyodide's filesystem, stores each posted value here, and hands
the HTML ``run_script`` returns to htmx, which morphs it into ``#hs-app``.

The script runs through the same ``execute_user_script`` as on the server, so
keys, placeholders, nav and error cards behave identically. State lives
in a plain dict instead of a Django session.

It must stay importable without Django so Pyodide only has to install yattag
and markdown.
"""

import importlib
import json
from pathlib import Path
from typing import Optional

from hstream import uploads
from hstream.runner import execute_user_script

APP_PATH = "/home/pyodide/app.py"


def _import_bundled_plugins() -> None:
    """Import the plugins ``hstream build`` bundled (there are no entry points
    in Pyodide); importing one registers its components (``hs.wa``)."""
    listing = Path(__file__).with_name("bundled_plugins.json")
    if listing.is_file():
        for module in json.loads(listing.read_text()):
            importlib.import_module(module)


_import_bundled_plugins()

# Component values keyed by component key: the browser's ``request.session``.
session: dict = {}


def set_component_value(component_id: str, new_value) -> None:
    session[component_id] = new_value


class _Upload:
    """Just enough of Django's ``UploadedFile`` for ``uploads.save_upload``."""

    def __init__(self, name: str, data: bytes):
        self.name = name
        self._data = bytes(data)

    def chunks(self):
        yield self._data


def save_upload(filename: str, data: bytes) -> Optional[str]:
    """Save an upload the way the server does: ``tmp/<session folder>/<name>``."""
    return uploads.save_upload(_Upload(filename, data), session)


def run_script(path: str = APP_PATH, trigger: Optional[str] = None) -> str:
    """Run the script top to bottom and return ``#hs-app``'s inner HTML.

    ``trigger`` is the key of the component that posted (``None`` for a rerun).
    """
    return execute_user_script(path, session, trigger)
