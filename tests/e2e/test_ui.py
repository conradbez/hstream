"""Placeholders, nav bar and htmx 4 behaviour in a real browser (T-TREE-*, T-NAV-*, T-UI-*)."""

import re

from playwright.sync_api import expect


def test_placeholder_overwrite_and_out_of_order(render):  # T-TREE-01, T-TREE-03
    page = render(
        """
from hstream import hs
top = hs.placeholder()
hs.markdown("Middle")
top.markdown("A")
top.markdown("Top")
"""
    )
    content = page.locator("#hs-content")
    expect(content).to_contain_text("Top")
    expect(page.locator("#hs-content p", has_text=re.compile("^A$"))).to_have_count(0)
    text = content.inner_text()
    assert text.index("Top") < text.index("Middle")


def test_placeholder_with_block_clear_and_section(render):  # T-TREE-04/05/07
    page = render(
        """
from hstream import hs
step = hs.checkbox("Step two", key="step")
p = hs.placeholder()
with p:
    hs.markdown("ONE")
    hs.markdown("TWO")
if step:
    with p:
        hs.markdown("THREE")
gone = hs.placeholder()
gone.markdown("Temp")
gone.clear()
with hs.html("section"):
    later = hs.placeholder()
later.markdown("Inside")
"""
    )
    content = page.locator("#hs-content")
    expect(content).to_contain_text("ONE")
    expect(content).to_contain_text("TWO")
    expect(content).not_to_contain_text("Temp")
    expect(page.locator("#hs-content section")).to_contain_text("Inside")

    page.locator("input[type=checkbox]").click()
    expect(content).to_contain_text("THREE")
    expect(content).not_to_contain_text("ONE")
    expect(content).not_to_contain_text("TWO")


def test_explicit_key_survives_conditional_shift(render):  # T-TREE-11
    page = render(
        """
from hstream import hs
if hs.checkbox("Show intro", key="intro"):
    hs.markdown("INTRO")
name = hs.text_input("Name", key="name")
hs.markdown(f"NAME={name}")
"""
    )
    content = page.locator("#hs-content")
    name = page.locator("input[type=text]")
    name.fill("Kept")
    name.press("Enter")
    expect(content).to_contain_text("NAME=Kept")
    page.locator("input[type=checkbox]").click()
    expect(content).to_contain_text("INTRO")
    expect(content).to_contain_text("NAME=Kept")
    expect(name).to_have_value("Kept")


def test_nav_function_items_and_header_placeholder(render):  # T-NAV-03, T-NAV-06
    page = render(
        """
from hstream import hs
header = hs.placeholder()
def brand():
    hs.markdown("**Brand**")
choice = hs.nav([brand, "Home", "Settings"], default_value="Home", key="nav")
hs.markdown(f"PAGE={choice}")
with header.nav_bar:
    hs.markdown(f"HEADER={choice}")
"""
    )
    nav = page.locator("#hs-content > div > nav")
    expect(nav.locator("strong")).to_have_text("Brand")
    expect(page.locator("#hs_main_0 nav.hs-nav-bar")).to_have_text("HEADER=Home")
    nav.locator("li a:has-text('Settings')").click()
    expect(page.locator("#hs_main_0")).to_have_text("HEADER=Settings")
    expect(page.locator("#hs-content")).to_contain_text("PAGE=Settings")


def test_stale_nav_clears(render):  # T-NAV-05
    page = render(
        """
from hstream import hs
if not hs.checkbox("Hide nav", key="hide"):
    hs.nav(["Home", "About"])
"""
    )
    expect(page.locator("nav li")).to_have_count(2)
    page.locator("input[type=checkbox]").click()
    expect(page.locator("nav")).to_have_count(0)


def test_focused_input_keeps_focus_and_caret(render):  # T-UI-01
    page = render(
        """
from hstream import hs
a = hs.text_input("A", key="a")
b = hs.checkbox("B", key="b")
hs.markdown(f"A={a} B={b}")
"""
    )
    content = page.locator("#hs-content")
    page.locator("input[type=checkbox]").click()
    expect(content).to_contain_text("B=True")
    a = page.locator("input[type=text]")
    a.click()
    a.type("hello")
    # A rerun triggered by something else lands while A is focused.
    page.evaluate(
        "htmx.ajax('POST', '/set_component_value?component_id=b&new_value=false', {target: '#hs-app', swap: 'innerMorph'})"
    )
    expect(content).to_contain_text("B=False")
    assert page.evaluate(
        "document.activeElement === document.querySelector('input[type=text]')"
    )
    assert page.evaluate("document.activeElement.selectionStart") == 5
    expect(a).to_have_value("hello")


def test_typed_value_survives_clicking_a_button(render):  # T-UI-02
    page = render(
        """
from hstream import hs
import time
a = hs.text_input("A", key="a")
if hs.button("Go", key="go"):
    time.sleep(0.3)
    hs.markdown(f"WENT with {a}")
"""
    )
    a = page.locator("input[type=text]")
    a.fill("typed")
    # Clicking the button blurs A (posting it) and clicks Go; both must land.
    page.locator("button:has-text('Go')").click()
    expect(page.locator("#hs-content")).to_contain_text("WENT with typed")
    expect(a).to_have_value("typed")


def test_enter_does_not_reload_the_page(render):  # T-UI-03
    page = render(
        """
from hstream import hs
with hs.html("form"):
    v = hs.text_input("In a form", key="v")
hs.markdown(f"V={v}")
"""
    )
    page.evaluate("window.__marker = 42")
    field = page.locator("input[type=text]")
    field.fill("enter")
    field.press("Enter")
    expect(page.locator("#hs-content")).to_contain_text("V=enter")
    assert page.evaluate("window.__marker") == 42


SLOW = """
from hstream import hs
import time
if hs.button("Slow", key="slow"):
    time.sleep(0.8)
    hs.markdown("SLOW DONE")
hs.text_input("Other", key="other")
"""


def test_spinner_shows_while_in_flight(render):  # T-UI-04
    page = render(SLOW)
    spinner = page.locator("#spinner")
    expect(spinner).not_to_have_class("htmx-indicator htmx-request")
    page.locator("button:has-text('Slow')").click()
    expect(spinner).to_have_class("htmx-indicator htmx-request")
    expect(page.locator("#hs-content")).to_contain_text("SLOW DONE")
    expect(spinner).to_have_class("htmx-indicator")
    assert (
        page.evaluate("document.getElementById('spinner').parentElement.id")
        == "hs-indicator"
    )


def test_in_flight_button_is_locked(render):  # T-UI-05
    page = render(SLOW)
    button = page.locator("button:has-text('Slow')")
    button.click()
    expect(button).to_be_disabled()
    # Other inputs stay usable; their requests queue behind the slow one.
    expect(page.locator("input[type=text]")).to_be_enabled()
    expect(page.locator("#hs-content")).to_contain_text("SLOW DONE")
    expect(button).to_be_enabled()


def test_double_click_submits_once(render):  # T-UI-05
    page = render(
        """
from hstream import hs
import time
if hs.button("Count", key="count"):
    time.sleep(0.5)
    hs.markdown("CLICK HANDLED")
"""
    )
    posts = []
    page.on("request", lambda r: r.method == "POST" and posts.append(r.url))
    page.locator("button:has-text('Count')").dblclick()
    expect(page.locator("#hs-content")).to_contain_text("CLICK HANDLED")
    page.wait_for_load_state("networkidle")
    assert len(posts) == 1, posts


def test_reload_resets_session(render):  # T-UI-07
    page = render(
        "from hstream import hs\nv = hs.text_input('V', key='v')\nhs.markdown(f'V=[{v}]')\n"
    )
    field = page.locator("input[type=text]")
    field.fill("remember")
    field.press("Enter")
    expect(page.locator("#hs-content")).to_contain_text("V=[remember]")
    page.reload()
    expect(page.locator("#hs-content")).to_contain_text("V=[]")


def test_queued_request_carries_the_newest_state(render):  # T-UI-08
    page = render(
        """
from hstream import hs
import time
a = hs.text_input("A", key="a")
if a:
    time.sleep(0.6)
b = hs.text_input("B", key="b")
hs.markdown(f"A=[{a}] B=[{b}]")
"""
    )
    first, second = page.locator("input[type=text]").all()
    first.fill("one")
    first.blur()  # slow request in flight
    second.fill("two")
    second.blur()  # queued: must carry the state the slow request returns
    expect(page.locator("#hs-content")).to_contain_text("A=[one] B=[two]")


def test_tabs_do_not_share_state(render, browser):  # T-UI-09
    url = render(
        "from hstream import hs\n"
        "a = hs.text_input('A', key='a')\n"
        "b = hs.text_input('B', key='b')\n"
        "hs.markdown(f'A=[{a}] B=[{b}]')\n"
    ).url
    # Two tabs in one browser context share cookies: with cookie sessions,
    # the second tab's GET / wiped the first tab's state.
    context = browser.new_context()
    try:
        tab1, tab2 = context.new_page(), context.new_page()
        tab1.goto(url)
        tab1.locator("input[type=text]").first.fill("kept")
        tab1.locator("input[type=text]").first.blur()
        expect(tab1.locator("#hs-content")).to_contain_text("A=[kept]")
        tab2.goto(url)
        expect(tab2.locator("#hs-content")).to_contain_text("A=[] B=[]")
        tab1.locator("input[type=text]").last.fill("x")
        tab1.locator("input[type=text]").last.blur()
        expect(tab1.locator("#hs-content")).to_contain_text("A=[kept] B=[x]")
    finally:
        context.close()
