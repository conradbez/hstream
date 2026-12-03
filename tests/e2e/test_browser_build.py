"""`hstream build` in a real browser: Python runs in the page via Pyodide (T-BROWSER-06).

The built site is served through Playwright's request routing, so no server
process is needed. Pyodide, htmx and Pico still come from their CDNs, so the
first run downloads Pyodide (~10 MB).
"""

import mimetypes

import pytest
from playwright.sync_api import expect

from hstream.browser.build import build

BASE = "https://hstream.test/"
BOOT_TIMEOUT = 180_000
TIMEOUT = 20_000

SCRIPT = """
from hstream import hs
header = hs.placeholder()
name = hs.text_input("Name", key="name")
hs.markdown(f"Hello **{name}**")
header.markdown("**Brand**")
if hs.button("Click me", key="btn"):
    hs.markdown("BUTTON WAS CLICKED")
picked = hs.multiselect(["Red", "Green"], key="colours")
hs.markdown(f"PICKED={picked}")
"""


@pytest.fixture
def built_page(tmp_path, browser):
    app = tmp_path / "app.py"
    app.write_text(SCRIPT)
    dist = build(app, tmp_path / "dist")
    problems = []

    def serve(route):
        rel = route.request.url[len(BASE) :].split("?")[0] or "index.html"
        path = dist / rel
        if route.request.method != "GET" or not path.is_file():
            # Reaching here means the Pyodide interception missed a request.
            problems.append(f"unserved {route.request.method} {rel}")
            return route.fulfill(status=405, body="not served")
        route.fulfill(
            body=path.read_bytes(),
            content_type=mimetypes.guess_type(str(path))[0]
            or "application/octet-stream",
        )

    page = browser.new_page()
    page.on("pageerror", lambda error: problems.append(f"JS error: {error}"))
    page.route(BASE + "**", serve)
    page.goto(BASE)
    yield page
    page.close()
    assert not problems, problems


def test_browser_build_runs_and_morphs(built_page):
    page = built_page
    content = page.locator("#hs-content")
    expect(page.locator("#container_for_name")).to_be_visible(timeout=BOOT_TIMEOUT)
    expect(page.locator("#hs_main_0")).to_contain_text("Brand")
    expect(page.locator("#hs-boot-status")).to_have_count(0)

    page.fill("#container_for_name input", "Ada")
    page.keyboard.press("Tab")
    expect(content).to_contain_text("Hello Ada", timeout=TIMEOUT)

    # Morphed, not replaced: the same input node survives the rerun.
    page.evaluate(
        "window._marker = document.querySelector('#container_for_name input')"
    )
    page.click("#container_for_btn button")
    expect(content).to_contain_text("BUTTON WAS CLICKED", timeout=TIMEOUT)
    assert page.evaluate(
        "window._marker === document.querySelector('#container_for_name input')"
    )

    page.locator("#container_for_colours summary").click()
    page.locator("#container_for_colours input[value='Green']").check()
    page.locator("#container_for_colours button[type=submit]").click()
    expect(content).to_contain_text("PICKED=['Green']", timeout=TIMEOUT)
    expect(content).not_to_contain_text("BUTTON WAS CLICKED")
