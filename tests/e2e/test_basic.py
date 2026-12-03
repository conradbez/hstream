"""Core widgets in a real browser."""

from playwright.sync_api import expect


def test_markdown(render):
    page = render("from hstream import hs\nhs.markdown('Hello world')")
    expect(page.locator("#hs-content")).to_contain_text("Hello world")


def test_button(render):
    page = render(
        """
from hstream import hs
hs.markdown('Hello world')
if hs.button('Press me'):
    hs.markdown('pressed')
"""
    )
    content = page.locator("#hs-content")
    expect(content).not_to_contain_text("pressed")
    page.locator("button:has-text('Press me')").click()
    expect(content).to_contain_text("pressed")


def test_text(render):
    page = render(
        """
from hstream import hs
text = hs.text_input('Enter text')
hs.markdown(f'TEXT={text}')
"""
    )
    text_input = page.locator("#hs-content input")
    text_input.type("my text value")
    text_input.press("Enter")
    expect(page.locator("#hs-content")).to_contain_text("TEXT=my text value")


def test_number_input(render):
    page = render(
        """
from hstream import hs
number = hs.number_input('Enter number', default_value=5)
hs.markdown(f'NUMBER={number}')
"""
    )
    expect(page.locator("#hs-content")).to_contain_text("NUMBER=5")
    number_input = page.locator("input[type=number]")
    number_input.fill("10")
    number_input.press("Enter")
    expect(page.locator("#hs-content")).to_contain_text("NUMBER=10")


def test_select_box(render):
    page = render(
        """
from hstream import hs
option = hs.select_box(['Option 1', 'Option 2', 'Option 3'], default_value='Option 1')
hs.markdown(f'CHOSEN={option}')
"""
    )
    page.locator("select").select_option("Option 2")
    expect(page.locator("#hs-content")).to_contain_text("CHOSEN=Option 2")
    expect(page.locator("select")).to_have_value("Option 2")


def test_checkbox_toggles(render):
    page = render(
        """
from hstream import hs
checked = hs.checkbox('Check me', default_value=False)
hs.markdown(f'CHECKED={checked}')
"""
    )
    content = page.locator("#hs-content")
    checkbox = page.locator("input[type=checkbox]")
    checkbox.click()
    expect(content).to_contain_text("CHECKED=True")
    expect(checkbox).to_be_checked()
    checkbox.click()
    expect(content).to_contain_text("CHECKED=False")
    expect(checkbox).not_to_be_checked()


def test_slider(render):
    page = render(
        "from hstream import hs\nv = hs.slider('S', 0, 10, 2)\nhs.markdown(f'V={v}')\n"
    )
    page.locator("input[type=range]").fill("7")
    expect(page.locator("#hs-content")).to_contain_text("V=7")
