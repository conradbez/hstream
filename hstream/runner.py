"""Run a user script into a fresh render tree.

Shared by the Django views and the in-browser (Pyodide) runtime, so it must
not import Django.
"""

import os
import sys
import traceback
from pathlib import Path
from typing import Dict, MutableMapping, Optional, Tuple

from yattag.simpledoc import html_escape

from hstream.context import run_context
from hstream.tree import RenderTree


def execute_user_script(
    file_path, session: MutableMapping, trigger: Optional[str] = None
) -> str:
    """Run the user's script top to bottom and return ``#hs-app``'s inner HTML.

    An exception stops the script: whatever rendered before it stays on the
    page, followed by an error card pointing at the failing line.

    ``trigger`` is the key of the component whose POST started this run.
    """
    file_path = str(Path(file_path).resolve())
    # Let the script import modules that sit next to it, as `python app.py` would.
    script_dir = os.path.dirname(file_path)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    tree = RenderTree()
    with run_context(tree, session, trigger):
        try:
            code = _compiled(file_path)
            exec(code, {"__name__": "__main__", "__file__": file_path})
        except Exception as error:
            tree.add_error(_describe_error(error, file_path))
    return tree.render()


# path -> ((mtime_ns, size), code): recompile only when the file changes, so
# edits still apply on the next interaction.
_code_cache: Dict[str, Tuple[Tuple[int, int], object]] = {}


def _compiled(file_path: str):
    stat = os.stat(file_path)
    stamp = (stat.st_mtime_ns, stat.st_size)
    cached = _code_cache.get(file_path)
    if cached and cached[0] == stamp:
        return cached[1]
    code = compile(Path(file_path).read_text(), file_path, "exec")
    _code_cache[file_path] = (stamp, code)
    return code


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
