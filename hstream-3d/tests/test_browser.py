"""Real Chromium against `hstream run`: both viewers load from their CDNs, a
click posts a pick, and the pin renders. Needs network access and WebGL
(SwiftShader in headless Chromium)."""

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

EXAMPLE = Path(__file__).parents[1] / "examples" / "pick_demo.py"
PORT = 9125
BABYLON_READY = """(() => { const v = document.querySelector('babylon-viewer');
  try { return !!(v && v.viewerDetails && v.viewerDetails.model); }
  catch (e) { return false } })()"""


def _online() -> bool:
    try:
        urllib.request.urlopen("https://modelviewer.dev/", timeout=5)
        return True
    except Exception as error:
        return hasattr(error, "code")


pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not _online(), reason="model CDNs unreachable"),
]


@pytest.fixture(scope="module")
def server():
    process = subprocess.Popen(
        [sys.executable, "-m", "hstream", "run", str(EXAMPLE)],
        env={**os.environ, "PORT": str(PORT)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + 30
    while True:
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
            break
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)
    yield f"http://127.0.0.1:{PORT}/"
    os.killpg(process.pid, signal.SIGTERM)
    process.wait(timeout=10)


@pytest.fixture
def page(server):
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch(
            args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"]
        )
        page = browser.new_page(viewport={"width": 1100, "height": 1300})
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(server)
        yield page
        browser.close()


def settle(page):
    page.wait_for_timeout(1500)
    page.wait_for_function("!document.querySelector('.htmx-request')")


def click_center(page, selector):
    box = page.locator(selector).bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.45)


def picks(page):
    return [t for t in page.locator("#hs-content p").all_inner_texts() if "point" in t]


def test_model_viewer_click_posts_pick_and_pins(page):
    page.wait_for_function(
        "(document.querySelector('model-viewer') || {}).loaded", timeout=60000
    )
    page.wait_for_timeout(500)
    click_center(page, "model-viewer")
    settle(page)
    assert any("Astronaut_mat" in t for t in picks(page))
    assert page.locator("model-viewer [slot^=hotspot-0-]").inner_text() == "Here"
    # dragging (orbiting) is not a click
    box = page.locator("model-viewer").bounding_box()
    x, y = box["x"] + 100, box["y"] + 100
    before = picks(page)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 60, y, steps=5)
    page.mouse.up()
    settle(page)
    assert picks(page) == before
    assert page.errors == []


def test_babylon_click_posts_pick_and_pins(page):
    page.wait_for_function(BABYLON_READY, timeout=60000)
    page.wait_for_timeout(1000)
    page.locator("babylon-viewer").scroll_into_view_if_needed()
    click_center(page, "babylon-viewer")
    settle(page)
    assert any("BoomBox" in t for t in picks(page))
    assert page.locator("babylon-viewer-annotation").count() == 1
    assert '"hs0-' in page.locator("babylon-viewer").get_attribute("hotspots")
    assert page.errors == []


def _pin_follows_clicks(page, viewer, pin):
    box = page.locator(viewer).bounding_box()
    y = box["y"] + box["height"] * 0.45
    for fraction in (0.42, 0.58, 0.47):  # each click moves the one pin there
        x = box["x"] + box["width"] * fraction
        page.mouse.click(x, y)
        settle(page)
        pin_box = page.locator(pin).bounding_box()
        assert abs(pin_box["x"] + pin_box["height"] / 2 - x) < 20
        assert page.locator(pin).count() == 1


def test_model_viewer_reclick_moves_pin(page):
    page.wait_for_function(
        "(document.querySelector('model-viewer') || {}).loaded", timeout=60000
    )
    page.wait_for_timeout(500)
    _pin_follows_clicks(page, "model-viewer", "model-viewer .hs-annotation")
    assert page.errors == []


def test_babylon_reclick_moves_pin(page):
    page.wait_for_function(BABYLON_READY, timeout=60000)
    page.wait_for_timeout(1000)
    page.locator("babylon-viewer").scroll_into_view_if_needed()
    _pin_follows_clicks(
        page, "babylon-viewer", "babylon-viewer-annotation .hs-annotation"
    )
    assert page.errors == []
