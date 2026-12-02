import os
import sys
import traceback
from pathlib import Path
from typing import MutableMapping, Optional

from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.views.decorators.http import require_GET, require_POST
from yattag.simpledoc import html_escape

from hstream.context import run_context
from hstream.template import render_page
from hstream.tree import RenderTree

UPLOAD_DIR = Path("tmp")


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


def _script_path() -> str:
    return os.environ["HS_FILE_TO_RUN"]


@require_GET
def index(request: HttpRequest):
    """A fresh visit: reset the session and serve the fully rendered page."""
    request.session.flush()
    app_html = execute_user_script(_script_path(), request.session)
    return HttpResponse(render_page(app_html))


@require_POST
def set_component_value(request: HttpRequest):
    """Store one component's new value, rerun the script, return ``#hs-app``."""
    component_id = request.GET.get("component_id")
    if not component_id:
        return HttpResponseBadRequest("component_id query parameter is required")

    if "new_value" in request.FILES:
        new_value = _save_upload(request.FILES["new_value"])
        if new_value is None:
            return HttpResponseBadRequest("uploaded file has no usable name")
    elif "hs_multiple" in request.POST:
        # multiselect: every checked box submits its own new_value.
        new_value = request.POST.getlist("new_value")
    else:
        new_value = request.POST.get("new_value", request.GET.get("new_value"))

    request.session[component_id] = new_value
    return HttpResponse(execute_user_script(_script_path(), request.session))


def _save_upload(uploaded_file) -> Optional[str]:
    # Keep only the final path component so "../../x" can't escape UPLOAD_DIR.
    filename = Path(uploaded_file.name.replace("\\", "/")).name
    if filename in {"", ".", ".."}:
        return None
    UPLOAD_DIR.mkdir(exist_ok=True)
    with open(UPLOAD_DIR / filename, "wb") as f:
        for chunk in uploaded_file.chunks():
            f.write(chunk)
    return filename
