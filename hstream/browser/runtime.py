"""In-browser (Pyodide) runtime for hstream.

This is the browser counterpart of ``hstream/django_server/hs/views.py``: it
runs the user's script and returns the HTML it built, but with no Django,
no HTTP and no session table. State lives in a plain dict held by the page,
and the JavaScript side (``hstream_browser.js``) hands the returned HTML to
htmx, which morphs it into the DOM.

It must stay importable without Django or bs4 so Pyodide only has to install
yattag and markdown.
"""

import builtins
from pathlib import Path

from hstream.template import error_html
from hstream.utils import split_code_into_blocks

# Component values the user has entered, keyed by component key. This plays
# the role of ``request.session`` on the server: components read it through
# the ``_hs_session`` builtin (see ``ComponentsGeneric.component_value``).
session: dict = {}

UPLOAD_DIR = Path("tmp")


def set_component_value(component_id: str, new_value):
    session[component_id] = new_value


def save_upload(filename: str, data: bytes) -> str:
    """Store an uploaded file the way the Django view does: ``tmp/<name>``."""
    UPLOAD_DIR.mkdir(exist_ok=True)
    name = Path(filename).name  # never let a filename escape tmp/
    (UPLOAD_DIR / name).write_bytes(bytes(data))
    return name


def run_script(code: str) -> str:
    """Run the user's script top to bottom and return the HTML it produced."""
    builtins._hs_session = session
    namespace = {"__builtins__": builtins}
    users_hs = None
    line, block = 0, ""
    try:
        for line, block in enumerate(split_code_into_blocks(code)):
            # The filename is load bearing: component keys are derived from
            # frames whose filename contains HS_STREAM_USER_FILE.
            compiled = compile(block, f"HS_STREAM_USER_FILE_LINE_{line}", "exec")
            exec(compiled, namespace)
        users_hs = _find_hs(namespace)
        if users_hs is None:
            return error_html.format(
                error="Seems your file does not import hs `from hstream import hs`"
            )
        return users_hs.doc.getvalue()
    except Exception as e:
        partial = ""
        users_hs = users_hs or _find_hs(namespace)
        if users_hs is not None:
            partial = users_hs.doc.getvalue()
        return partial + error_html.format(
            error=_escape(f"Line: {line}, code: {block} - {type(e).__name__}: {e}")
        )
    finally:
        # Always start the next run from an empty document, otherwise the
        # previous run's elements reappear as ghosts.
        if users_hs is not None:
            users_hs.clear()


def _find_hs(namespace):
    for value in namespace.values():
        if value.__class__.__name__ == "hs":
            return value
    return None


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
