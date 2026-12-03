import os
from pathlib import Path

from django.http import HttpRequest, HttpResponse, HttpResponseBadRequest
from django.views.decorators.http import require_GET, require_POST

from hstream.runner import execute_user_script
from hstream.template import render_page
from hstream.uploads import save_upload


def _script_path() -> str:
    return os.environ["HS_FILE_TO_RUN"]


@require_GET
def index(request: HttpRequest):
    """A fresh visit: reset the session and serve the fully rendered page."""
    request.session.flush()
    app_html = execute_user_script(_script_path(), request.session)
    return HttpResponse(render_page(app_html, title=Path(_script_path()).stem))


@require_POST
def set_component_value(request: HttpRequest):
    """Store one component's new value, rerun the script, return ``#hs-app``."""
    component_id = request.GET.get("component_id")
    if not component_id:
        return HttpResponseBadRequest("component_id query parameter is required")

    if "new_value" in request.FILES:
        new_value = save_upload(request.FILES["new_value"], request.session)
        if new_value is None:
            return HttpResponseBadRequest("uploaded file has no usable name")
    elif "hs_multiple" in request.POST:
        # multiselect: every checked box submits its own new_value.
        new_value = request.POST.getlist("new_value")
    else:
        new_value = request.POST.get("new_value", request.GET.get("new_value"))

    request.session[component_id] = new_value
    return HttpResponse(execute_user_script(_script_path(), request.session))
