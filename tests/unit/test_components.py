"""Component HTML and value formatting (T-COMP-*, T-TREE-11 unit side)."""

import re

import pytest

from hstream import component, hs


def test_markdown_renders_html_and_non_strings(run):  # T-COMP-01
    r = run(lambda: (hs.markdown("**bold**"), hs.markdown(2 + 2)))
    assert "<strong>bold</strong>" in r.html
    assert "<p>4</p>" in r.html


def test_text_input_escapes_value(run):  # T-COMP-02
    evil = '<script>alert(1)</script>"a&b'
    r = run(lambda: hs.text_input("T", key="t"), session={"t": evil})
    assert r.value == evil
    assert "<script>alert(1)" not in r.html
    assert 'value="&lt;script>alert(1)&lt;/script>&quot;a&amp;b"' in r.html


def test_text_input_cleared_value_does_not_revert_to_default(run):  # T-COMP-02
    r = run(
        lambda: hs.text_input("T", default_value="dflt", key="t"), session={"t": ""}
    )
    assert r.value == ""
    assert 'value=""' in r.html


def test_text_input_default_and_placeholder(run):
    r = run(lambda: hs.text_input("T", "dflt", placeholder="type here"))
    assert r.value == "dflt"
    assert 'value="dflt"' in r.html and 'placeholder="type here"' in r.html


@pytest.mark.parametrize(
    "stored, expected",
    [(None, 0), ("0", 0), ("-3", -3), ("2.5", 2.5), ("", 0), ("abc", 0)],
)
def test_number_input_parsing(run, stored, expected):  # T-COMP-03
    session = {} if stored is None else {"n": stored}
    r = run(lambda: hs.number_input("N", key="n"), session=session)
    assert r.value == expected
    assert type(r.value) is type(expected)


def test_number_input_zero_default_is_kept(run):  # T-COMP-03
    r = run(lambda: hs.number_input("N", default_value=0))
    assert r.value == 0 and 'value="0"' in r.html


def test_select_box_marks_selected_and_returns_option(run):  # T-COMP-04
    r = run(lambda: hs.select_box([1, 2, 3], key="s"), session={"s": "2"})
    assert r.value == 2
    assert '<option value="2" selected="">2</option>' in r.html
    assert '<option value="1">1</option>' in r.html


@pytest.mark.parametrize(
    "stored, expected",
    [(None, ["Red"]), (["Red", "Green"], ["Red", "Green"]), ([], [])],
)
def test_multiselect_values(run, stored, expected):  # T-COMP-05
    session = {} if stored is None else {"m": stored}
    r = run(
        lambda: hs.multiselect(
            ["Red", "Green", "Blue"], default_value=["Red"], key="m"
        ),
        session=session,
    )
    assert r.value == expected
    checked = re.findall(r'value="(\w+)" checked=""', r.html)
    assert checked == expected
    assert 'name="hs_multiple"' in r.html


def test_slider_defaults_to_min_and_parses(run):  # T-COMP-06
    r = run(lambda: hs.slider("S", 10, 20, key="s"))
    assert r.value == 10
    assert 'type="range" value="10" min="10" max="20"' in r.html
    assert '<output for="s" class="hs-slider-value">10</output>' in r.html
    assert run(lambda: hs.slider("S", 0, 9, key="s"), session={"s": "7"}).value == 7


@pytest.mark.parametrize(
    "stored, expected", [(None, False), ("true", True), ("false", False)]
)
def test_checkbox_returns_bool_and_posts_the_toggled_value(
    run, stored, expected
):  # T-COMP-07
    session = {} if stored is None else {"c": stored}
    r = run(lambda: hs.checkbox("C", key="c"), session=session)
    assert r.value is expected
    toggled = "false" if expected else "true"
    assert f"component_id=c&amp;new_value={toggled}" in r.html
    assert ('checked=""' in r.html) is expected


def test_button_is_one_shot(run):  # T-COMP-08
    session = {"b": "true"}  # what the click's POST stored
    button = lambda: hs.button("B", key="b")  # noqa: E731
    assert run(button, session).value is False
    assert run(button, session, trigger="b").value is True
    # Another component's POST: the stored "true" doesn't fire it again.
    assert run(button, session, trigger="other").value is False


def test_button_full_width(run):
    r = run(lambda: hs.button("Wide", full_width=True))
    assert 'type="button" style="width: 100%"' in r.html


def test_pyplot_png(run):  # T-COMP-09
    import base64

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1])
    r = run(lambda: hs.pyplot(fig, height="150px"))
    src = re.search(r'src="data:image/png;base64,([^"]+)"', r.html).group(1)
    assert base64.b64decode(src).startswith(b"\x89PNG")
    assert len(src) > 1000
    assert 'height="150px" />' in r.html


def test_write_dataframe(run):  # T-COMP-10
    import pandas as pd

    r = run(lambda: hs.write_dataframe(pd.DataFrame({"alpha": [1], "beta": [2]})))
    assert "<table" in r.html and "<th>alpha</th>" in r.html and "<td>2</td>" in r.html
    assert 'class="False"' not in r.html and 'class="dataframe"' not in r.html

    striped = run(lambda: hs.write_dataframe(pd.DataFrame({"a": [1]}), striped=True))
    assert '<table class="striped">' in striped.html

    empty = run(lambda: hs.write_dataframe(pd.DataFrame()))
    assert "<table" in empty.html


def test_file_upload_states(run, tmp_path, monkeypatch):  # T-COMP-11 (unit side)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tmp" / "abc").mkdir(parents=True)
    (tmp_path / "tmp" / "abc" / "a b.txt").write_text("hi")
    (tmp_path / "secret.txt").write_text("no")

    empty = run(lambda: hs.file_upload("F", accept=".txt", key="f"))
    assert empty.value is None
    assert 'type="file" accept=".txt"' in empty.html

    own = {"_hs_upload_dir": "abc", "f": "tmp/abc/a b.txt"}
    uploaded = run(lambda: hs.file_upload("F", key="f"), session=own)
    assert uploaded.value == "tmp/abc/a b.txt"
    assert open(uploaded.value).read() == "hi"
    assert "Current file: a b.txt" in uploaded.html
    assert "component_id=f&amp;new_value=" in uploaded.html  # Remove button

    removed = run(lambda: hs.file_upload("F", key="f"), session={**own, "f": ""})
    assert removed.value is None


@pytest.mark.parametrize(
    "forged",
    ["secret.txt", "../secret.txt", "tmp/abc/../../secret.txt", "tmp/other/a b.txt"],
)
def test_file_upload_rejects_paths_outside_its_folder(
    run, tmp_path, monkeypatch, forged
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "tmp" / "abc").mkdir(parents=True)
    (tmp_path / "tmp" / "other").mkdir()
    (tmp_path / "tmp" / "other" / "a b.txt").write_text("someone else's")
    (tmp_path / "secret.txt").write_text("no")
    r = run(
        lambda: hs.file_upload("F", key="f"),
        session={"_hs_upload_dir": "abc", "f": forged},
    )
    assert r.value is None
    assert 'type="file"' in r.html


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_set_primary_color(run, theme):  # T-COMP-12
    r = run(
        lambda: hs.set_primary_color(color="blue", color_intensity=600, for_theme=theme)
    )
    assert "--pico-primary-background: var(--pico-color-blue-600);" in r.html
    assert "<style>" in r.html
    assert "Test" not in r.html


@component
def badge(self, label, key=None, **kwargs):
    with self.tag("span", ("class", "badge")):
        self.text(f"{label}:{kwargs['value']}")
    return lambda v: f"formatted-{v}"


def test_custom_component_on_hs_and_placeholder(run):  # T-COMP-13
    def script():
        a = hs.badge("one", key="b1")
        p = hs.placeholder()
        b = p.badge("two")
        return a, b

    r = run(script, session={"b1": "stored"})
    assert r.value == ("formatted-stored", "formatted-None")
    assert '<span class="badge">one:stored</span>' in r.html
    assert re.search(
        r'id="hs_main_1"><div id="container_for_hs_main_1_0"><span class="badge">two',
        r.html,
    )


def test_positional_default_value_is_used(run):
    assert run(lambda: hs.text_input("T", "positional")).value == "positional"


def test_grid_and_html_attributes(run):
    def script():
        with hs.grid(klass="extra"):
            hs.markdown("cell")
        with hs.html("div", ("style", "width: 50%;"), id="box"):
            hs.text("<raw>")

    r = run(script)
    assert '<div class="extra">' in r.html or '<div class="grid"' in r.html
    assert '<div style="width: 50%;" id="box">&lt;raw&gt;</div>' in r.html


def test_doc_proxy_api(run):
    def script():
        with hs.doc.tag("center"):
            hs.doc.asis("<b>x</b>")
        with hs.tag("figcaption"):
            hs.text("cap")

    r = run(script)
    assert "<center><b>x</b></center>" in r.html
    assert "<figcaption>cap</figcaption>" in r.html


def test_every_public_component_is_documented():
    """docs/features/components.md must mention every public `hs` method."""
    from pathlib import Path

    docs = (
        Path(__file__).parents[2] / "docs" / "features" / "components.md"
    ).read_text()
    import inspect

    builder_api = {
        "tag",
        "stag",
        "text",
        "asis",
        "line",
        "doc",
        "attr",
        "component_value",
    }

    def is_builtin(name):
        # Skip @component functions other tests and scripts registered.
        attr = inspect.getattr_static(type(hs), name)
        func = attr.fget if isinstance(attr, property) else attr
        return getattr(func, "__module__", "").startswith("hstream")

    public = {
        name
        for name in dir(type(hs))
        if not name.startswith("_") and name not in builder_api and is_builtin(name)
    }
    assert {"markdown", "placeholder", "nav", "set_primary_color"} <= public
    missing = sorted(name for name in public if f"hs.{name}" not in docs)
    assert not missing, f"undocumented in components.md: {missing}"


def test_inputs_sit_inside_their_labels(run):
    """Pico's pattern: the label wraps its control, so they are linked."""
    r = run(lambda: hs.text_input("Name", key="t"))
    assert re.search(r"<label>Name<input [^>]*type=\"text\"[^>]*></label>", r.html)
    r = run(lambda: hs.number_input("Age", key="n"))
    assert re.search(r"<label>Age<input [^>]*type=\"number\"[^>]*></label>", r.html)
    r = run(lambda: hs.select_box(["a"], key="s", title="Pick"))
    assert re.search(r"<label>Pick<select .*</select></label>", r.html)
    r = run(lambda: hs.select_box(["a"], key="s"))
    assert "<label>" not in r.html


def test_nav_items_are_focusable_links(run):
    r = run(lambda: hs.nav(["Home"], key="nav"))
    assert re.search(r'<li><a href="#" hx-post="[^"]*new_value=Home"', r.html)
