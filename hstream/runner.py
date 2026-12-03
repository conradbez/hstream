"""Run a user script into a fresh render tree.

Shared by the Django views and the in-browser (Pyodide) runtime, so it must
not import Django.
"""

import os
import sys
import traceback
from pathlib import Path
from typing import MutableMapping

from yattag.simpledoc import html_escape

from hstream.context import run_context
from hstream.tree import RenderTree


def execute_user_script(file_path, session: MutableMapping) -> str:
    """Run the user's script top to bottom and return ``#hs-app``'s inner HTML.

    An exception stops the script: whatever rendered before it stays on the
    page, followed by an error card pointing at the failing line.
    """
    file_path = str(Path(file_path).resolve())
    # Let the script import modules that sit next to it, as `python app.py` would.
    script_dir = os.path.dirname(file_path)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    tree = RenderTree()
    with run_context(tree, session):
        try:
            source = Path(file_path).read_text()
            code = compile(source, file_path, "exec")
            exec(code, {"__name__": "__main__", "__file__": file_path})
        except Exception as error:
            tree.add_error(_describe_error(error, file_path))
    return tree.render()


def _describe_error(error: Exception, file_path: str) -> str:
    """Error card body: the exception, then the user-script frames only."""
    if isinstance(error, SyntaxError) and error.filename == file_path:
        where = [f"line {error.lineno}: {(error.text or '').strip()}"]
    else:
        frames = traceback.extract_tb(error.__traceback__)
        where = [
            f"line {frame.lineno}: {frame.line}"
            for frame in frames
            if frame.filename == file_path
        ]
    summary = "".join(traceback.format_exception_only(type(error), error)).strip()
    html = f"<strong>{html_escape(summary)}</strong>"
    if where:
        html += f"<pre><code>{html_escape(chr(10).join(where))}</code></pre>"
    return html
