import os
import subprocess
import sys
from pathlib import Path

DJANGO_DIR = Path(__file__).parent / "django_server"


def run_server(file: Path) -> None:
    manage = str(DJANGO_DIR / "manage.py")
    subprocess.run([sys.executable, manage, "migrate", "--verbosity", "0"], check=True)

    env = {**os.environ, "HS_FILE_TO_RUN": str(Path(file).resolve())}
    command = [sys.executable, manage, "runserver"]
    if os.environ.get("PORT"):
        print(f"found port in env, using port {os.environ['PORT']}")
        command.append(f"0.0.0.0:{os.environ['PORT']}")
    try:
        subprocess.run(command, env=env)
    except KeyboardInterrupt:
        pass
