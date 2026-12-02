"""Playwright against the live server.

``render(script)`` serves ``script`` and returns a loaded page. Every page also
records JS exceptions and failed (>= 400) responses, and the test fails if any
occurred (T-UI-06).
"""

import pytest
from playwright.sync_api import expect, sync_playwright

from ..conftest import write_py_script

# Assertions auto-retry up to this long; a rerun is one synchronous POST.
TIMEOUT = 10_000


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def render(live_server, browser):
    expect.set_options(timeout=TIMEOUT)
    pages, problems = [], []

    def _render(script):
        write_py_script(script)
        page = browser.new_page()
        page.on("pageerror", lambda error: problems.append(f"JS error: {error}"))
        page.on(
            "response",
            lambda r: r.status >= 400 and problems.append(f"{r.status} {r.url}"),
        )
        page.goto(live_server + "/")
        page.wait_for_load_state("networkidle")
        pages.append(page)
        return page

    yield _render
    for page in pages:
        page.close()
    assert not problems, problems
