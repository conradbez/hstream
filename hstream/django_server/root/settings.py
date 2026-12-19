"""Settings for the Django app embedded in HStream.

HStream only needs routing, request parsing and signing. State travels in the
page as a signed token (see ``hs/views.py``), so there are no cookies, no
database and nothing to migrate: any process (or several) can serve any
request.
"""

import os

from django.core.management.utils import get_random_secret_key

# Off unless asked for. Script errors are rendered as error cards either way;
# DEBUG only changes Django's own error pages (and must stay off in deploys).
DEBUG = os.environ.get("HS_DEBUG", "").lower() in {"1", "true", "yes"}

# Signs the state token. Without HS_SECRET_KEY every process makes its own key,
# which is fine for one process but resets open pages when it restarts and
# breaks across several processes: set it in deploys.
SECRET_KEY = os.environ.get("HS_SECRET_KEY") or get_random_secret_key()

ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = []

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    # No CSRF middleware: components POST directly from plain HTML/HTTP clients.
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "root.urls"
WSGI_APPLICATION = "root.wsgi.application"
DATABASES = {}


# `hstream run`'s autoreloader watches only imported .py files; hstream reads
# its page and error templates once, so also restart when one of them changes.
def _watch_templates(sender, **kwargs):
    from pathlib import Path

    import hstream

    sender.watch_dir(Path(hstream.__file__).parent / "templates", "*.html")


from django.utils.autoreload import autoreload_started  # noqa: E402

autoreload_started.connect(_watch_templates)
