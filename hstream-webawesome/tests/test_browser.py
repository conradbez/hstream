"""Real Chromium against `hstream run`: Web Awesome loads from its CDN, values
post through htmx, and morphs keep client-side state. Needs network access."""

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

EXAMPLE = Path(__file__).parents[1] / "examples" / "showcase.py"
PORT = 9124


def _online() -> bool:
    try:
        urllib.request.urlopen("https://ka-f.webawesome.com/", timeout=5)
        return True
    except Exception as error:  # HTTP errors still mean the host answered
        return hasattr(error, "code")


pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(not _online(), reason="Web Awesome CDN unreachable"),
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
        browser = p.chromium.launch()
        page = browser.new_page()
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        page.goto(server)
        page.wait_for_function("!!customElements.get('wa-select')")
        page.wait_for_timeout(500)
        yield page
        browser.close()


def settle(page):
    page.wait_for_timeout(400)
    page.wait_for_function("!document.querySelector('.htmx-request')")


def values(page):
    return page.locator("wa-details p").evaluate("e => e.textContent")


def test_controls_round_trip_and_keep_client_state(page):
    page.locator("wa-details").evaluate("e => e.open = true")
    page.locator("wa-tab[panel=advanced]").click()

    box = page.locator("wa-input").first.locator("input")
    box.fill("Bob")
    box.press("Tab")
    settle(page)
    assert page.locator("wa-callout").first.inner_text() == "Hello, Bob!"

    page.locator("wa-switch").click()
    settle(page)
    assert page.locator("wa-callout").first.inner_text() == "HELLO, BOB!"

    page.locator("wa-checkbox").click()
    settle(page)
    assert "agree=True" in values(page)
    page.locator("wa-checkbox").click()
    settle(page)
    assert "agree=False" in values(page)

    page.locator("wa-radio[value=L]").click()
    settle(page)
    assert "size=L" in values(page)

    pet = page.locator("wa-select").first
    pet.click()
    pet.locator("wa-option[value=Fish]").click()
    settle(page)
    assert "pet=Fish" in values(page)

    toppings = page.locator("wa-select").nth(1)
    toppings.click()
    toppings.locator("wa-option[value=Olives]").click()
    toppings.locator("wa-option[value=Onions]").click()
    page.keyboard.press("Escape")
    settle(page)
    assert "toppings=['Olives', 'Onions']" in values(page)

    page.locator("wa-slider[range]").evaluate(
        "e => { e.minValue = 20; e.maxValue = 70;"
        " e.dispatchEvent(new Event('change', {bubbles: true})) }"
    )
    settle(page)
    assert "price=20-70" in values(page)

    tags = page.locator("wa-tag-input input")
    tags.fill("django")
    tags.press("Enter")
    tags.press("Tab")
    settle(page)
    assert "tags=['htmx', 'django']" in values(page)

    page.locator("wa-dropdown wa-button").click()
    page.locator("wa-dropdown-item[value=Share]").click()
    settle(page)
    assert "action=Share" in values(page)

    page.locator("wa-button", has_text="Click me").click()
    settle(page)
    assert "action=None" in values(page) and "clicked=True" in values(page)

    # ~12 morphs later the browser-side state is still there
    assert page.locator("wa-details").evaluate("e => e.open") is True
    assert page.locator("wa-tab-group").evaluate("e => e.active") == "advanced"
    assert page.locator("wa-tab-panel[name=advanced]").is_visible()
    assert page.errors == []


def test_dialog_stays_open_while_its_form_posts(page):
    page.locator("wa-button", has_text="Settings").click()
    page.wait_for_function("document.querySelector('wa-dialog').open")
    box = page.locator("wa-dialog wa-input input")
    box.fill("Zed")
    box.press("Tab")
    settle(page)
    assert page.locator("wa-dialog").evaluate("e => e.open") is True
    assert "nickname=Zed" in page.locator("wa-dialog").inner_text()
    page.locator("wa-dialog wa-button", has_text="Close").click()
    page.wait_for_function("!document.querySelector('wa-dialog').open")
    assert page.errors == []


def test_stepper_moves_with_data_stepper_buttons(page):
    page.wait_for_function("!!customElements.get('wa-stepper')")
    stepper = page.locator("wa-stepper")
    card_button = page.locator("wa-card wa-button")
    card_button.filter(has_text="Continue").click()
    settle(page)
    assert stepper.evaluate("e => e.active") == "shipping"
    assert page.locator("wa-step[name=cart]").evaluate("e => e.completed")
    # the script disables Continue until there's an address
    assert card_button.filter(has_text="Continue").evaluate("e => e.disabled")
    address = page.locator("wa-input[label=Address] input")
    address.fill("1 Main St")
    address.press("Tab")
    settle(page)
    card_button.filter(has_text="Continue").click()
    settle(page)
    assert stepper.evaluate("e => e.active") == "payment"
    assert "Paying by Card" in page.locator("wa-callout").last.inner_text()
    page.locator("wa-step[name=cart]").click()  # clickable=True
    settle(page)
    assert stepper.evaluate("e => e.active") == "cart"
    assert page.errors == []


def test_split_panel_keeps_dragged_position_across_reruns(page):
    panel = page.locator("wa-split-panel")
    panel.evaluate("e => { e.position = 55; }")
    page.locator("wa-split-panel wa-radio[value=Mars]").click()
    settle(page)
    assert "Mars" in page.locator("wa-split-panel h3").inner_text()
    assert round(panel.evaluate("e => e.position")) == 55
    assert page.errors == []
