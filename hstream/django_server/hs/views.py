"""The two endpoints. State travels in the page, not in a cookie.

Every response ends with ``<input type="hidden" id="hs-state" name="hs_state">``
holding the run's state (component values, ``hs.state``, the upload folder),
signed with ``SECRET_KEY``. Every POST sends it back; the browser shell adds
it to each request as it leaves the queue, so it is always the newest one.
Each tab (or agent) carries its own state, there is no size cap beyond the
request body's, and any process with the same key can serve any request.
"""

import os
from pathlib import Path

from django.core import signing
from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.views.decorators.http import require_GET, require_POST
from yattag.simpledoc import html_escape

from hstream.runner import execute_user_script
from hstream.template import render_page
from hstream.uploads import save_upload

STATE_FIELD = "hs_state"
_SALT = "hstream.state"


def _script_path() -> str:
    return os.environ["HS_FILE_TO_RUN"]


def _run(state: dict, trigger: str = None) -> str:
    """Run the script; return ``#hs-app``'s inner HTML with the new token."""
    html = execute_user_script(_script_path(), state, trigger=trigger)
    token = signing.dumps(state, salt=_SALT, compress=True)
    return (
        f'{html}<input type="hidden" id="hs-state" name="{STATE_FIELD}" '
        f'value="{html_escape(token)}" />'
    )


@require_GET
def index(request: HttpRequest):
    """A fresh visit: empty state, the fully rendered page."""
    app_html = _run({})
    return HttpResponse(render_page(app_html, title=Path(_script_path()).stem))


@require_POST
def set_component_value(request: HttpRequest):
    """Store one component's new value, rerun the script, return ``#hs-app``."""
    component_id = request.GET.get("component_id")
    if not component_id:
        return HttpResponseBadRequest("component_id query parameter is required")

    token = request.POST.get(STATE_FIELD)
    try:
        # No token: a client that skipped GET / starts from empty state.
        state = signing.loads(token, salt=_SALT) if token else {}
    except signing.BadSignature:
        return HttpResponseBadRequest(
            f"{STATE_FIELD} is not a token this app signed (was it edited, or "
            "signed by a server with another HS_SECRET_KEY?)"
        )
    if not isinstance(state, dict):
        return HttpResponseBadRequest(f"{STATE_FIELD} does not hold an object")

    if "new_value" in request.FILES:
        new_value = save_upload(request.FILES["new_value"], state)
        if new_value is None:
            return HttpResponseBadRequest("uploaded file has no usable name")
    elif "hs_multiple" in request.POST:
        # multiselect: every checked box submits its own new_value.
        new_value = request.POST.getlist("new_value")
    else:
        new_value = request.POST.get("new_value", request.GET.get("new_value"))

    state[component_id] = new_value
    return HttpResponse(_run(state, trigger=component_id))
