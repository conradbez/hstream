"""file_upload, pyplot, dataframes, multiselect and nav in a real browser.

Assertions are scoped to the element under test (not a body-wide substring)
and use Playwright's auto-retrying ``expect`` rather than fixed sleeps.
"""

from pathlib import Path

from playwright.sync_api import expect

UPLOAD = """
from hstream import hs
path = hs.file_upload('Pick a file', accept='.txt')
hs.markdown(f'FILE={path}')
if path:
    hs.markdown(f'CONTENT={open(path).read()}')
"""


def test_file_upload_renders_input(render):
    page = render(UPLOAD)
    file_input = page.locator("#hs-content input[type=file]")
    expect(file_input).to_have_count(1)
    expect(file_input).to_have_attribute("accept", ".txt")
    expect(page.locator("#hs-content")).to_contain_text("FILE=None")


def test_file_upload_round_trips_filename_and_remove(render, tmp_path):  # T-COMP-11
    upload = tmp_path / "hstream_test_upload.txt"
    upload.write_text("hello test file")
    page = render(UPLOAD)
    page.locator("#hs-content input[type=file]").set_input_files(str(upload))
    content = page.locator("#hs-content")
    expect(content).to_contain_text(f"Current file: {upload.name}")
    expect(content).to_contain_text("CONTENT=hello test file")
    # The server keeps it in a per-session folder under ./tmp/.
    saved = content.inner_text().split("FILE=")[1].split()[0]
    assert saved.startswith("tmp/") and saved.endswith(upload.name)
    try:
        page.locator("#hs-content button:has-text('Remove')").click()
        expect(content).to_contain_text("FILE=None")
        expect(page.locator("#hs-content input[type=file]")).to_have_count(1)
    finally:
        Path(saved).unlink(missing_ok=True)
        Path(saved).parent.rmdir()


def test_pyplot_renders_png_data_uri(render):  # T-COMP-09
    page = render(
        """
from hstream import hs
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig, ax = plt.subplots()
ax.plot([0, 1, 2], [0, 1, 4])
hs.pyplot(fig, key='myplot')
"""
    )
    img = page.locator("#hs-content img")
    expect(img).to_have_count(1)
    src = img.get_attribute("src")
    assert src.startswith("data:image/png;base64,")
    assert len(src) > 1000, f"plot data URI implausibly short: {len(src)} chars"
    # The browser actually decoded it.
    assert img.evaluate("el => el.naturalWidth") > 0


def test_write_dataframe_renders_table(render):  # T-COMP-10
    page = render(
        """
from hstream import hs
import pandas as pd
hs.write_dataframe(pd.DataFrame({'alpha': [1, 2], 'beta': [3, 4]}), striped=True)
"""
    )
    table = page.locator("#hs-content table")
    expect(table).to_have_count(1)
    expect(table).to_have_class("striped")
    headers = table.locator("thead th")
    expect(headers.nth(1)).to_have_text("alpha")
    expect(headers.nth(2)).to_have_text("beta")
    expect(table.locator("tbody tr")).to_have_count(2)
    first_row = table.locator("tbody tr").nth(0).locator("td")
    expect(first_row.nth(0)).to_have_text("1")
    expect(first_row.nth(1)).to_have_text("3")


MULTI = """
from hstream import hs
selected = hs.multiselect(['Red', 'Green', 'Blue'], default_value=[])
hs.markdown(f'SELECTED={selected}')
"""


def test_multiselect_renders_all_options(render):
    page = render(MULTI)
    expect(page.locator("#hs-content input[type=checkbox]")).to_have_count(3)
    for option in ("Red", "Green", "Blue"):
        expect(
            page.locator(f"#hs-content input[type=checkbox][value='{option}']")
        ).to_have_count(1)
    expect(page.locator("#hs-content")).to_contain_text("SELECTED=[]")


def test_multiselect_submit_round_trips_selection(render):  # T-COMP-05
    page = render(MULTI)
    content = page.locator("#hs-content")
    page.locator("#hs-content summary").click()
    page.locator("#hs-content input[value='Green']").check()
    page.locator("#hs-content input[value='Blue']").check()
    page.locator("#hs-content button[type=submit]").click()
    expect(content).to_contain_text("SELECTED=['Green', 'Blue']")

    # Unchecking everything stores [] rather than "no value".
    page.locator("#hs-content summary").click()
    page.locator("#hs-content input[value='Green']").uncheck()
    page.locator("#hs-content input[value='Blue']").uncheck()
    page.locator("#hs-content button[type=submit]").click()
    expect(content).to_contain_text("SELECTED=[]")


NAV = """
from hstream import hs
page = hs.nav(['Home', 'About'])
hs.markdown(f'PAGE={page}')
"""


def test_nav_renders_items(render):
    page = render(NAV)
    items = page.locator("#hs-content nav li a")
    expect(items).to_have_count(2)
    expect(items.nth(0)).to_have_text("Home")
    expect(items.nth(1)).to_have_text("About")
    hx_post = page.locator("#hs-content nav li a").nth(1).get_attribute("hx-post")
    assert "new_value=About" in hx_post, hx_post


def test_nav_is_visible_to_the_user(render):  # T-NAV-01
    page = render(NAV)
    expect(page.locator("#hs-content nav")).to_be_visible()
    expect(page.locator("#hs-nav")).to_have_count(0)
    expect(page.locator("script[src*=hyperscript]")).to_have_count(0)


def test_nav_click_switches_page(render):  # T-NAV-02
    page = render(NAV)
    page.locator("#hs-content nav li a:has-text('About')").click()
    expect(page.locator("#hs-content")).to_contain_text("PAGE=About")
    expect(page.locator("#hs-content nav")).to_be_visible()
    expect(page.locator("nav a[aria-current=page]")).to_have_text("About")


SHOT = """
from hstream import hs
with hs.html("section", id="report"):
    hs.markdown("Quarterly report")
path = hs.screenshot("Snap", target="#report", key="shot")
hs.markdown(f'SHOT={path}')
"""


def test_screenshot_captures_target_as_png(render):
    page = render(SHOT)
    page.locator("#hs-content button:has-text('Snap')").click()
    content = page.locator("#hs-content")
    expect(content).to_contain_text("SHOT=tmp/", timeout=30_000)
    saved = Path(content.inner_text().split("SHOT=")[1].split()[0])
    try:
        data = saved.read_bytes()
        assert data.startswith(b"\x89PNG") and len(data) > 1000
        expect(page.locator("img[alt='Latest screenshot']")).to_have_count(1)
    finally:
        saved.unlink(missing_ok=True)
        saved.parent.rmdir()
