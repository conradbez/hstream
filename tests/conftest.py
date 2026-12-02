"""Shared fixtures.

Tests are layered (see test-overview.md) and marked by directory:

* ``tests/unit``        -> ``unit``  (pure Python)
* ``tests/http_client`` -> ``http``  (in-process Django test Client)
* ``tests/live``        -> ``live`` + ``e2e`` (real ``hstream run`` process)
* ``tests/e2e``         -> ``e2e``   (Playwright against a real server)

``pytest -m "not e2e"`` runs the fast layers without starting any server.
"""

import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).parent
SCRIPT_FILE = TESTS_DIR / "file_to_run.py"
LIVE_PORT = 9000

_MARKERS_BY_DIR = {
    "unit": ("unit",),
    "http_client": ("http",),
    "live": ("live", "e2e"),
    "e2e": ("e2e",),
}


_LAYER_ORDER = list(_MARKERS_BY_DIR)


def _layer(item) -> str:
    return Path(item.fspath).relative_to(TESTS_DIR).parts[0]


def pytest_collection_modifyitems(config, items):
    for item in items:
        for marker in _MARKERS_BY_DIR.get(_layer(item), ()):
            item.add_marker(marker)
    # Fast layers first so they fail fast. It is also required: Playwright's
    # sync API leaves an asyncio loop running, after which Django refuses
    # database access (SynchronousOnlyOperation) in the in-process HTTP tests.
    items.sort(
        key=lambda item: _LAYER_ORDER.index(_layer(item))
        if _layer(item) in _LAYER_ORDER
        else len(_LAYER_ORDER)
    )


def write_py_script(contents: str) -> None:
    """Replace the script the live server runs. It is read on every request,
    so the next request sees the new contents without a restart."""
    SCRIPT_FILE.write_text(contents)


def wait_for_http(url: str, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def start_server(script: Path, port: int, cwd: Path = None) -> subprocess.Popen:
    """``python -m hstream run <script>`` with ``PORT=<port>``, ready to serve."""
    process = subprocess.Popen(
        [sys.executable, "-m", "hstream", "run", str(script)],
        env={**os.environ, "PORT": str(port)},
        cwd=cwd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        # runserver's autoreloader forks a child; a new session lets us stop both.
        start_new_session=True,
    )
    try:
        wait_for_http(f"http://127.0.0.1:{port}/")
    except Exception:
        stop_server(process)
        raise
    return process


def stop_server(process: subprocess.Popen) -> None:
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)


@pytest.fixture(scope="session")
def live_server():
    """Base URL of a real ``hstream run`` serving ``tests/file_to_run.py``."""
    write_py_script("")
    process = start_server(SCRIPT_FILE, LIVE_PORT)
    try:
        yield f"http://127.0.0.1:{LIVE_PORT}"
    finally:
        stop_server(process)
        SCRIPT_FILE.unlink(missing_ok=True)
