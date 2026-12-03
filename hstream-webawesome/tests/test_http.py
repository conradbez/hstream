"""hs.wa over plain HTTP: what a browser's htmx or an agent posts."""

import re
from html import unescape

SCRIPT = """
from hstream import hs
name = hs.wa.input("Name", key="name")
on = hs.wa.switch("On", key="on")
tags = hs.wa.tag_input("Tags", key="tags")
low, high = hs.wa.slider("P", range=True, key="p")
go = hs.wa.button("Go", key="go")
hs.markdown(f"name={name} on={on} tags={tags} p={low}-{high} go={go}")
"""


def out(response):
    return re.search(r"<p>(.*?)</p>", response.content.decode()).group(1)


def test_get_has_controls_and_assets(app):
    html = app(SCRIPT).get("/").content.decode()
    assert "<wa-input" in html and "webawesome.loader.js" in html
    posts = [unescape(u) for u in re.findall(r'hx-post="([^"]+)"', html)]
    assert "/set_component_value?component_id=go&new_value=true" in posts


def test_round_trips(app):
    c = app(SCRIPT)
    c.get("/")
    url = "/set_component_value?component_id="
    assert "name=Ada" in out(c.post(url + "name", {"new_value": "Ada"}))
    # checked switch sends its value; unchecked sends nothing (URL fallback)
    assert "on=True" in out(c.post(url + "on&new_value=false", {"new_value": "true"}))
    assert "on=False" in out(c.post(url + "on&new_value=false"))
    r = c.post(url + "tags", {"new_value": ["a", "b"], "hs_multiple": "1"})
    assert "tags=[&#x27;a&#x27;, &#x27;b&#x27;]" in out(r) or "tags=['a', 'b']" in out(
        r
    )
    r = c.post(url + "tags", {"hs_multiple": "1"})
    assert "tags=[]" in out(r)
    assert "p=10-40" in out(c.post(url + "p", {"new_value": "10,40"}))
    assert "go=True" in out(c.post(url + "go&new_value=true"))
    assert "go=False" in out(c.post(url + "name", {"new_value": "Ada"}))
