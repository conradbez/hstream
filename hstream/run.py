import os
import subprocess
import sys
from pathlib import Path

from django.core.management.utils import get_random_secret_key

DJANGO_DIR = Path(__file__).parent / "django_server"


def run_server(file: Path) -> None:
    env = {
        **os.environ,
        "HS_FILE_TO_RUN": str(Path(file).resolve()),
        # One key for the whole run, so the autoreloader's restarts keep
        # open pages' state tokens valid. Set HS_SECRET_KEY yourself to keep them across runs.
        "HS_SECRET_KEY": os.environ.get("HS_SECRET_KEY") or get_random_secret_key(),
    }
    command = [sys.executable, str(DJANGO_DIR / "manage.py"), "runserver"]
    if os.environ.get("PORT"):
        # PORT means a deploy (the generated Dockerfile sets it): one process,
        # no file-watching autoreloader. Scripts are still reread on change.
        print(f"found port in env, using port {os.environ['PORT']}")
        command += ["--noreload", f"0.0.0.0:{os.environ['PORT']}"]
    try:
        subprocess.run(command, env=env)
    except KeyboardInterrupt:
        pass
