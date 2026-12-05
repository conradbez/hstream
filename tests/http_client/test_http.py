"""Plain-HTML HTTP contract through Django's test Client (T-HTTP-*, T-CONC-*, T-COMP-* HTTP side)."""

import re
import threading

from django.core.files.uploadedfile import SimpleUploadedFile

from .conftest import content, nav, post_targets, state_token

HELLO = """
from hstream import hs
name = hs.text_input("What's your name?", key="name")
hs.markdown(f"Hello, **{name}**!")
"""


def test_get_returns_full_rendered_page(app):  # T-HTTP-01
    response = app(HELLO).get("/")
    html = response.content.decode()
    assert response.status_code == 200
    assert html.startswith("<!DOCTYPE html>")
    assert 'id="hs-content"' in html
    assert "What&#x27;s your name?" in html or "What's your name?" in html
    assert "hyperscript" not in html and "run_hs" not in html
    assert "<title>app</title>" in html  # the script's filename


def test_post_returns_updated_fragment_in_one_hop(app):  # T-HTTP-02
    client = app(HELLO)
    client.get("/")
    response = client.post(
        "/set_component_value?component_id=name", {"new_value": "Ada"}
    )
    html = response.content.decode()
    assert response.status_code == 200
    assert html.startswith('<main class="container" id="hs-content">')
    assert "<!DOCTYPE" not in html
    assert "Hello, <strong>Ada</strong>!" in html
    assert 'value="Ada"' in html


AGENT_APP = """
from hstream import hs
page = hs.nav(["Home", "About"], default_value="Home", key="nav")
if page == "Home":
    name = hs.text_input("What's your name?")
    hs.markdown(f"Hello, **{name}**!")
else:
    hs.markdown("ABOUT PAGE")
"""


def test_agent_discovers_actions_from_html(app):  # T-HTTP-03
    client = app(AGENT_APP)
    page = client.get("/").content.decode()

    # Find the text box's endpoint from the markup alone - no hardcoded keys.
    # Nav items carry their value in the URL; the text box posts it in the body.
    text_input_url = next(u for u in post_targets(page) if "new_value=" not in u)
    page = client.post(text_input_url, {"new_value": "Agent42"}).content.decode()
    assert "Hello, <strong>Agent42</strong>!" in page

    about_url = next(u for u in post_targets(nav(page)) if "new_value=About" in u)
    page = client.post(about_url).content.decode()
    assert "ABOUT PAGE" in content(page)
    assert 'aria-current="page">About' in nav(page)


def test_fresh_get_resets_session(app):  # T-HTTP-04
    client = app(HELLO)
    client.get("/")
    client.post("/set_component_value?component_id=name", {"new_value": "Alice"})
    html = client.get("/").content.decode()
    assert "Alice" not in html


def test_missing_component_id_is_400(app):  # T-HTTP-05
    client = app(HELLO)
    assert client.post("/set_component_value", {"new_value": "x"}).status_code == 400


def test_unknown_component_id_is_harmless(app):  # T-HTTP-05
    client = app(HELLO)
    response = client.post("/set_component_value?component_id=nope", {"new_value": "x"})
    assert response.status_code == 200
    assert "Hello" in response.content.decode()


def test_polling_endpoints_are_gone(app):  # T-HTTP-06
    client = app(HELLO)
    assert client.get("/run_hs").status_code == 404
    assert client.get("/partial_or_full_html_content").status_code == 404


def test_wrong_methods_are_rejected(app):
    client = app(HELLO)
    assert client.get("/set_component_value?component_id=name").status_code == 405
    assert client.post("/").status_code == 405


def test_concurrent_sessions_are_isolated(app):  # T-CONC-01
    source = """
import time
from hstream import hs
name = hs.text_input("Name", key="name")
time.sleep(0.1)
hs.markdown(f"NAME=[{name}]")
"""
    app(source)
    from django.test import Client

    results, errors = {}, []

    def user(name):
        try:
            client = Client()
            client.get("/")
            seen = []
            for _ in range(3):
                html = client.post(
                    "/set_component_value?component_id=name", {"new_value": name}
                ).content.decode()
                seen.append(html)
            results[name] = seen
        except Exception as error:  # pragma: no cover - surfaced below
            errors.append(error)

    threads = [threading.Thread(target=user, args=(n,)) for n in ("Alice", "Bob")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    for name, other in (("Alice", "Bob"), ("Bob", "Alice")):
        for html in results[name]:
            assert f"NAME=[{name}]" in html
            assert other not in html


def test_exception_renders_error_card_after_earlier_output(app):  # T-CONC-02
    client = app(
        """
from hstream import hs
hs.markdown("BEFORE")
if hs.button("Boom", key="boom"):
    1 / 0
hs.markdown("AFTER")
"""
    )
    client.get("/")
    html = client.post(
        "/set_component_value?component_id=boom&new_value=true"
    ).content.decode()
    assert "BEFORE" in html and "AFTER" not in html
    assert "ZeroDivisionError: division by zero" in html
    assert "line 5: 1 / 0" in html
    # The next request runs cleanly on a fresh tree.
    html = client.post(
        "/set_component_value?component_id=other", {"new_value": "x"}
    ).content.decode()
    assert "ZeroDivisionError" not in html
    assert html.count("BEFORE") == 1 and "AFTER" in html


def test_syntax_error_renders_error_card(app):  # T-CONC-03
    response = app("from hstream import hs\nhs.markdown('x'\n").get("/")
    html = response.content.decode()
    assert response.status_code == 200
    assert "SyntaxError" in html and "line 2" in html


def test_script_without_hs_import_errors_cleanly(app):  # T-CONC-03
    html = app("hs.markdown('x')\n").get("/").content.decode()
    assert "NameError" in html


def test_empty_script(app):  # T-CONC-04
    response = app("").get("/")
    assert response.status_code == 200
    assert (
        '<main class="container" id="hs-content"></main>' in response.content.decode()
    )


def test_helper_module_writes_into_the_active_request(app, tmp_path):  # T-CONC-05
    (tmp_path / "helpers.py").write_text(
        "from hstream import hs\n"
        "def header(text):\n"
        "    hs.markdown(f'HEADER {text}')\n"
        "    return hs.placeholder()\n"
    )
    client = app(
        """
from hstream import hs
from helpers import header
slot = header("one")
name = hs.text_input("Name", key="name")
slot.markdown(f"SLOT {name}")
"""
    )
    first = client.get("/").content.decode()
    assert first.count("HEADER one") == 1
    second = client.post(
        "/set_component_value?component_id=name", {"new_value": "Z"}
    ).content.decode()
    assert second.count("HEADER one") == 1  # no ghost elements on rerun
    assert second.index("SLOT Z") < second.index("Name")


def test_placeholder_over_http(app):  # T-TREE-01/03/06 HTTP side
    html = (
        app(
            """
from hstream import hs
top = hs.placeholder()
empty = hs.placeholder()
hs.markdown("Middle")
top.markdown("A")
top.markdown("Top")
"""
        )
        .get("/")
        .content.decode()
    )
    assert "<p>A</p>" not in html
    assert html.index("Top") < html.index("Middle")
    assert '<div id="hs_main_1"></div>' in html


def test_loop_inputs_round_trip_independently(app):  # T-TREE-09 HTTP side
    client = app(
        """
from hstream import hs
values = [hs.text_input(f"Row {i}") for i in range(3)]
hs.markdown(f"VALUES={values}")
"""
    )
    page = client.get("/").content.decode()
    urls = post_targets(page)
    assert len(set(urls)) == 3
    client.post(urls[1], {"new_value": "middle"})
    page = client.post(urls[2], {"new_value": "last"}).content.decode()
    assert (
        "VALUES=[&#x27;&#x27;, &#x27;middle&#x27;, &#x27;last&#x27;]" in page
        or "VALUES=['', 'middle', 'last']" in page
    )


def test_duplicate_key_over_http(app):  # T-TREE-10 HTTP side
    html = (
        app(
            "from hstream import hs\nhs.markdown('a', key='dup')\nhs.markdown('b', key='dup')\n"
        )
        .get("/")
        .content.decode()
    )
    assert "Duplicate component keys: dup" in html


def test_explicit_key_survives_conditional_shift(app):  # T-TREE-11
    client = app(
        """
from hstream import hs
if hs.checkbox("Show intro", key="intro"):
    hs.markdown("INTRO")
name = hs.text_input("Name", key="name")
hs.markdown(f"NAME={name}")
"""
    )
    client.get("/")
    client.post("/set_component_value?component_id=name", {"new_value": "Kept"})
    html = client.post(
        "/set_component_value?component_id=intro&new_value=true"
    ).content.decode()
    assert "INTRO" in html and "NAME=Kept" in html


def test_nav_clicks_and_stale_nav_clears(app):  # T-NAV-01/02/05
    client = app(
        """
from hstream import hs
page = hs.nav(["Home", "About", "Bare"], default_value="Home", key="nav")
hs.markdown(f"PAGE={page}")
if page == "Bare":
    hs.button("Back", key="back")
"""
    )
    html = client.get("/").content.decode()
    assert "Home" in nav(html) and "PAGE=Home" in content(html)
    html = client.post(
        "/set_component_value?component_id=nav&new_value=About"
    ).content.decode()
    assert "PAGE=About" in content(html) and "About" in nav(html)

    # A script that only sometimes renders a nav bar has no <nav> otherwise.
    client = app(
        """
from hstream import hs
hide = hs.checkbox("Hide nav", key="hide")
if not hide:
    hs.nav(["NAVITEM"], key="nav")
"""
    )
    assert "NAVITEM" in nav(client.get("/").content.decode())
    html = client.post(
        "/set_component_value?component_id=hide&new_value=true"
    ).content.decode()
    assert "<nav" not in html and "NAVITEM" not in html


def test_text_input_escaping_and_clearing(app):  # T-COMP-02
    client = app(
        """
from hstream import hs
t = hs.text_input("T", default_value="dflt", key="t")
hs.markdown(f"LEN={len(t)}")
"""
    )
    client.get("/")
    html = client.post(
        "/set_component_value?component_id=t",
        {"new_value": "<script>alert(1)</script>"},
    ).content.decode()
    assert "<script>alert(1)</script>" not in html
    html = client.post(
        "/set_component_value?component_id=t", {"new_value": ""}
    ).content.decode()
    assert "LEN=0" in html


def test_number_input_zero_and_negative(app):  # T-COMP-03
    client = app(
        "from hstream import hs\nn = hs.number_input('N', default_value=5, key='n')\nhs.markdown(f'N={n!r}')\n"
    )
    client.get("/")
    assert (
        "N=0"
        in client.post(
            "/set_component_value?component_id=n", {"new_value": "0"}
        ).content.decode()
    )
    assert (
        "N=-2"
        in client.post(
            "/set_component_value?component_id=n", {"new_value": "-2"}
        ).content.decode()
    )
    assert (
        "N=5"
        in client.post(
            "/set_component_value?component_id=n", {"new_value": ""}
        ).content.decode()
    )


def test_select_box_persists_across_other_widgets(app):  # T-COMP-04
    client = app(
        """
from hstream import hs
choice = hs.select_box(["One", "Two"], default_value="One", key="s")
hs.text_input("Other", key="o")
hs.markdown(f"CHOICE={choice}")
"""
    )
    client.get("/")
    client.post("/set_component_value?component_id=s", {"new_value": "Two"})
    html = client.post(
        "/set_component_value?component_id=o", {"new_value": "x"}
    ).content.decode()
    assert "CHOICE=Two" in html
    assert '<option value="Two" selected="">' in html


MULTI = """
from hstream import hs
selected = hs.multiselect(["Red", "Green", "Blue"], default_value=["Blue"], key="m")
hs.markdown(f"SELECTED={selected}")
"""


def test_multiselect_submit_and_uncheck_all(app):  # T-COMP-05
    client = app(MULTI)
    client.get("/")
    html = client.post(
        "/set_component_value?component_id=m",
        {"hs_multiple": "1", "new_value": ["Red", "Green"]},
    ).content.decode()
    assert (
        "SELECTED=[&#x27;Red&#x27;, &#x27;Green&#x27;]" in html
        or "SELECTED=['Red', 'Green']" in html
    )
    html = client.post(
        "/set_component_value?component_id=m", {"hs_multiple": "1"}
    ).content.decode()
    assert "SELECTED=[]" in html


def test_slider_update(app):  # T-COMP-06
    client = app(
        "from hstream import hs\nv = hs.slider('S', 0, 10, 3, key='s')\nhs.markdown(f'V={v}')\n"
    )
    assert "V=3" in client.get("/").content.decode()
    html = client.post(
        "/set_component_value?component_id=s", {"new_value": "8"}
    ).content.decode()
    assert "V=8" in html and 'value="8"' in html


def test_checkbox_toggle(app):  # T-COMP-07
    client = app(
        "from hstream import hs\nc = hs.checkbox('C', key='c')\nhs.markdown(f'C={c!r}')\n"
    )
    assert "C=False" in client.get("/").content.decode()
    for value, expected in (
        ("true", "C=True"),
        ("false", "C=False"),
        ("true", "C=True"),
    ):
        html = client.post(
            f"/set_component_value?component_id=c&new_value={value}"
        ).content.decode()
        assert expected in html


def test_button_one_shot_over_http(app):  # T-COMP-08
    client = app(
        """
from hstream import hs
if hs.button("Go", key="go"):
    hs.markdown("CLICKED")
hs.text_input("T", key="t")
"""
    )
    assert "CLICKED" not in client.get("/").content.decode()
    assert (
        "CLICKED"
        in client.post(
            "/set_component_value?component_id=go&new_value=true"
        ).content.decode()
    )
    html = client.post(
        "/set_component_value?component_id=t", {"new_value": "typing"}
    ).content.decode()
    assert "CLICKED" not in html


FILE_APP = """
from hstream import hs
path = hs.file_upload('F', key='f')
hs.markdown(f'FILE={path}')
if path:
    hs.markdown(f'CONTENT={open(path).read()}')
"""


def upload(client, name, data=b"hello"):
    file = SimpleUploadedFile("placeholder.txt", data)
    file.name = name
    return client.post(
        "/set_component_value?component_id=f", {"new_value": file}
    ).content.decode()


def test_file_upload_round_trip_and_remove(app, tmp_path):  # T-COMP-11
    client = app(FILE_APP)
    client.get("/")
    html = upload(client, "my file.txt")
    assert "Current file: my file.txt" in html and "CONTENT=hello" in html
    saved = list((tmp_path / "tmp").glob("*/my file.txt"))
    assert len(saved) == 1 and saved[0].read_bytes() == b"hello"

    remove_url = next(u for u in post_targets(html) if "component_id=f" in u)
    html = client.post(remove_url).content.decode()
    assert "FILE=None" in html and 'type="file"' in html


def test_file_upload_path_traversal_is_sanitized(app, tmp_path):  # T-COMP-11
    client = app(FILE_APP)
    client.get("/")
    html = upload(client, "../../evil.txt", b"evil")
    assert "Current file: evil.txt" in html
    assert len(list((tmp_path / "tmp").glob("*/evil.txt"))) == 1
    assert not (tmp_path.parent / "evil.txt").exists()


def test_file_upload_value_cannot_be_forged(app, tmp_path):  # T-COMP-11
    (tmp_path / "secret.txt").write_text("SECRET")
    client = app(FILE_APP)
    client.get("/")
    html = client.post(
        "/set_component_value?component_id=f", {"new_value": "secret.txt"}
    ).content.decode()
    assert "FILE=None" in html and "SECRET" not in html


def test_uploads_are_separated_per_session(app, tmp_path):  # T-COMP-11
    from django.test import Client

    alice = app(FILE_APP)
    bob = Client()
    alice.get("/")
    bob.get("/")
    assert "CONTENT=from alice" in upload(alice, "data.csv", b"from alice")
    assert "CONTENT=from bob" in upload(bob, "data.csv", b"from bob")
    assert (
        "CONTENT=from alice"
        in alice.post("/set_component_value?component_id=x").content.decode()
    )
    assert len(list((tmp_path / "tmp").glob("*/data.csv"))) == 2


def test_custom_component_over_http(app):  # T-COMP-13
    client = app(
        """
from hstream import hs, component

@component
def counter(self, label, key=None, **kwargs):
    with self.tag("button", ("hx-post", f"/set_component_value?component_id={key}&new_value=1")):
        self.text(label)
    return lambda v: v == "1"

hs.markdown(f"CLICKED={hs.counter('Count', key='cnt')}")
"""
    )
    assert "CLICKED=False" in client.get("/").content.decode()
    assert (
        "CLICKED=True"
        in client.post(
            "/set_component_value?component_id=cnt&new_value=1"
        ).content.decode()
    )


SHOT_APP = """
from hstream import hs
with hs.html("section", id="report"):
    hs.markdown("report body")
path = hs.screenshot("Snap", target="#report", key="shot")
hs.markdown(f"SHOT={path}")
"""

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08"
    b"\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00"
    b"\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_screenshot_posts_like_an_upload(app):
    client = app(SHOT_APP)
    html = client.get("/").content.decode()
    assert 'data-hs-screenshot="#report"' in html and "SHOT=None" in html
    assert "modern-screenshot" in html and 'hx-trigger="hs-screenshot"' in html
    file = SimpleUploadedFile("screenshot-shot.png", PNG, "image/png")
    html = client.post(
        "/set_component_value?component_id=shot", {"new_value": file}
    ).content.decode()
    assert re.search(r"SHOT=tmp/\w+/screenshot-shot\.png", html)
    assert 'alt="Latest screenshot"' in html and "data:image/png;base64," in html


def test_screenshot_ignores_paths_outside_the_session(app):
    client = app(SHOT_APP)
    client.get("/")
    html = client.post(
        "/set_component_value?component_id=shot", {"new_value": "/etc/passwd"}
    ).content.decode()
    assert "SHOT=None" in html


STATE_APP = """
from hstream import hs
hs.state.setdefault("clicks", [])
if hs.button("Add", key="add"):
    hs.state["clicks"].append(len(hs.state["clicks"]))  # in place
hs.markdown(f"CLICKS={hs.state['clicks']}")
"""


def test_state_survives_posts_and_resets_on_get(app):  # T-STATE-04
    client = app(STATE_APP)
    assert "CLICKS=[]" in client.get("/").content.decode()
    client.post("/set_component_value?component_id=add&new_value=true")
    html = client.post("/set_component_value?component_id=add&new_value=true")
    assert "CLICKS=[0, 1]" in html.content.decode()
    assert "CLICKS=[]" in client.get("/").content.decode()


CACHE_APP = """
from hstream import hs
import counter

@hs.cache
def slow(x):
    counter.calls += 1
    return x * 2

n = hs.number_input("N", 1, key="n")
hs.markdown(f"RESULT={slow(n)} CALLS={counter.calls}")
"""


def test_cache_spans_reruns_and_sessions(app, tmp_path):  # T-STATE-05
    (tmp_path / "counter.py").write_text("calls = 0\n")
    client = app(CACHE_APP)
    assert "RESULT=2 CALLS=1" in client.get("/").content.decode()
    html = client.post("/set_component_value?component_id=n", {"new_value": "1"})
    assert "RESULT=2 CALLS=1" in html.content.decode()
    html = client.post("/set_component_value?component_id=n", {"new_value": "5"})
    assert "RESULT=10 CALLS=2" in html.content.decode()
    other = type(client)()  # a second visitor gets the cached result
    assert "RESULT=2 CALLS=2" in other.get("/").content.decode()


TWO_INPUTS = """
from hstream import hs
name = hs.text_input("Name", key="name")
city = hs.text_input("City", key="city")
hs.markdown(f"NAME={name} CITY={city}")
"""


def test_tabs_keep_separate_state(app):  # T-HTTP-08
    client = app(TWO_INPUTS)
    url = "/set_component_value?component_id="
    first = state_token(client.get("/").content.decode())
    first = state_token(
        client.post(
            url + "name", {"new_value": "Ada", "hs_state": first}
        ).content.decode()
    )
    # A second tab opens the app: it used to flush the first tab's session.
    second = state_token(client.get("/").content.decode())
    html = client.post(url + "city", {"new_value": "Oslo", "hs_state": first})
    assert "NAME=Ada CITY=Oslo" in html.content.decode()
    html = client.post(url + "city", {"new_value": "Rome", "hs_state": second})
    assert "NAME= CITY=Rome" in html.content.decode()


def test_state_needs_no_cookie(app):
    client = app(TWO_INPUTS)
    response = client.get("/")
    assert not response.cookies
    client.post("/set_component_value?component_id=name", {"new_value": "Ada"})
    client.cookies.clear()  # an agent with no cookie jar
    html = client.post("/set_component_value?component_id=city", {"new_value": "Oslo"})
    assert "NAME=Ada CITY=Oslo" in html.content.decode() and not html.cookies


def test_tampered_state_is_rejected(app):
    client = app(TWO_INPUTS)
    token = state_token(client.get("/").content.decode())
    payload, rest = token.split(":", 1)
    response = client.post(
        "/set_component_value?component_id=name",
        {"new_value": "x", "hs_state": payload + "x:" + rest},
    )
    assert response.status_code == 400 and b"hs_state" in response.content
