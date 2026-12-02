"""End-to-end test of the Pyodide build: Python runs in the page, htmx morphs.

The built site is served through Playwright's request routing, so no server
process or port is needed. Pyodide, htmx and pico still come from their CDNs.
"""

import mimetypes
import os
from contextlib import contextmanager

from playwright.sync_api import expect, sync_playwright

from hstream.browser.build import build

BASE = "https://hstream.test/"
BOOT_TIMEOUT = 180_000  # first Pyodide download is large
TIMEOUT = 20_000


def _launch_options():
    # Honour an HTTPS proxy when the environment requires one.
    opts = {}
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if proxy:
        opts["proxy"] = {"server": proxy}
    # Use a preinstalled browser when Playwright's own download doesn't match.
    if os.environ.get("CHROMIUM_PATH"):
        opts["executable_path"] = os.environ["CHROMIUM_PATH"]
    return opts


@contextmanager
def built_app(tmp_path, script):
    app = tmp_path / "app.py"
    app.write_text(script)
    dist = build(app, tmp_path / "dist")

    def serve(route):
        rel = route.request.url[len(BASE) :].split("?")[0] or "index.html"
        path = dist / rel
        if route.request.method != "GET" or not path.is_file():
            # Any request reaching here means the Pyodide interception missed.
            return route.fulfill(status=405, body="not served")
        route.fulfill(
            body=path.read_bytes(),
            content_type=mimetypes.guess_type(str(path))[0]
            or "application/octet-stream",
        )

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, **_launch_options())
        page = browser.new_page()
        page.route(BASE + "**", serve)
        page.goto(BASE)
        yield page
        browser.close()


def test_browser_build_runs_and_morphs(tmp_path):
    script = """
from hstream import hs
name = hs.text_input("Name", key="name")
hs.markdown(f"Hello **{name}**")
if hs.button("Click me", key="btn"):
    hs.markdown("BUTTON WAS CLICKED")
s = hs.select_box(["a", "b"], default_value="a", key="sel")
hs.markdown(f"select={s}")
"""
    with built_app(tmp_path, script) as page:
        expect(page.locator("#container_for_name")).to_be_visible(timeout=BOOT_TIMEOUT)
        container = page.locator("#hs-content")

        page.fill("input[type=text]", "Ada")
        page.keyboard.press("Tab")
        expect(container).to_contain_text("Hello Ada", timeout=TIMEOUT)

        # Morphed, not replaced: the same input node survives the rerun.
        page.evaluate("window._marker = document.querySelector('input[type=text]')")
        page.click("#btn")
        expect(container).to_contain_text("BUTTON WAS CLICKED", timeout=TIMEOUT)
        assert page.evaluate(
            "window._marker === document.querySelector('input[type=text]')"
        )

        page.select_option("select", "b")
        expect(container).to_contain_text("select=b", timeout=TIMEOUT)
        expect(container).not_to_contain_text("BUTTON WAS CLICKED")
