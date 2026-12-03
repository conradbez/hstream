"""hs.wa: generated coverage, HTML per control kind, value parsing."""

import inspect
import re

import hstream_webawesome
import pytest
from hstream_webawesome import COMPONENTS, WA_VERSION, WebAwesome

from hstream import hs


def test_every_manifest_component_is_on_hs_wa_and_raw():
    assert len(COMPONENTS) >= 70
    for tag, (method, _kind, _summary) in COMPONENTS.items():
        assert callable(getattr(hstream_webawesome.wa, method)), tag
        assert callable(getattr(hstream_webawesome.wa.raw, method)), tag
        assert tag.startswith("wa-")


def test_known_form_controls_are_classified():
    kinds = {tag: kind for tag, (_, kind, _) in COMPONENTS.items()}
    assert kinds["wa-input"] == "text"
    assert kinds["wa-checkbox"] == "bool"
    assert kinds["wa-select"] == "choice"
    assert kinds["wa-tag-input"] == "list"
    assert kinds["wa-button"] == "action"
    assert kinds["wa-card"] is None


def test_hs_wa_is_found_through_the_plugin_registry(run):
    r = run(lambda: hs.wa)
    assert isinstance(r.value, WebAwesome)


def test_generated_signature_has_typed_attributes():
    params = inspect.signature(WebAwesome.input).parameters
    assert "with_clear" in params and "placeholder" in params
    assert "Literal" in str(params["appearance"].annotation)


def test_assets_load_once_with_pinned_version(run):
    r = run(lambda: (hs.wa.badge("a"), hs.wa.badge("b"), hs.wa.input("x")))
    assert r.html.count("webawesome.loader.js") == 1
    assert f"webawesome@{WA_VERSION}/styles/themes/default.css" in r.html
    assert r.html.index("</main>") < r.html.index("webawesome.loader.js")


def test_theme_switches_stylesheet(run):
    r = run(lambda: (hs.wa.theme("awesome"), hs.wa.badge("a")))
    assert "/styles/themes/awesome.css" in r.html


def test_plain_element_attrs_content_and_stable_id(run):
    def script():
        with hs.wa.card(appearance="filled", with_header=True, klass="x"):
            hs.wa.badge("New", variant="brand", pill=True, data_role="b")

    r = run(script)
    assert (
        '<wa-card appearance="filled" with-header="" class="x" id="wa_hs_main_0">'
        in r.html
    )
    assert (
        '<wa-badge variant="brand" pill="" data-role="b" id="wa_hs_main_0_0">New'
        in r.html
    )


def test_false_and_none_attributes_are_omitted(run):
    r = run(lambda: hs.wa.badge("a", pill=False, variant=None))
    assert "pill" not in r.html and "variant" not in r.html


def test_text_input_is_its_own_container_and_escapes(run):
    r = run(lambda: hs.wa.input("Name", key="n"), session={"n": '<b>"x"'})
    assert r.value == '<b>"x"'
    assert re.search(
        r'<wa-input id="container_for_n" hx-post="/set_component_value\?component_id=n" hx-trigger="change"',
        r.html,
    )
    assert 'value="&lt;b>&quot;x&quot;"' in r.html
    assert 'label="Name"' in r.html and 'name="new_value"' in r.html
    assert "<div" not in r.html


def test_text_input_default(run):
    assert run(lambda: hs.wa.textarea("T", "hi")).value == "hi"
    assert run(lambda: hs.wa.input("T")).value == ""


@pytest.mark.parametrize(
    "stored, expected", [(None, False), ("true", True), ("false", False)]
)
def test_bool_controls(run, stored, expected):
    session = {} if stored is None else {"c": stored}
    r = run(lambda: hs.wa.switch("On", key="c"), session=session)
    assert r.value is expected
    assert "new_value=false" in r.html and 'value="true"' in r.html
    assert ('checked=""' in r.html) is expected
    assert ">On</wa-switch>" in r.html  # no label attribute: text is content


def test_number_controls(run):
    assert run(lambda: hs.wa.number_input("N", key="n"), {"n": "2.5"}).value == 2.5
    assert run(lambda: hs.wa.number_input("N", 4)).value == 4
    assert run(lambda: hs.wa.slider("S", min=5)).value == 5
    assert run(lambda: hs.wa.slider("S")).value == 0
    assert run(lambda: hs.wa.rating("R", key="r"), {"r": "4"}).value == 4


def test_range_slider(run):
    r = run(lambda: hs.wa.slider("P", range=True, min=0, max=10, key="p"), {"p": "2,7"})
    assert r.value == (2, 7)
    assert 'min-value="2"' in r.html and 'max-value="7"' in r.html
    assert "js:{new_value: this.minValue" in r.html
    assert run(lambda: hs.wa.slider("P", range=True, min=1, max=9)).value == (1, 9)


def test_select_returns_original_option(run):
    r = run(lambda: hs.wa.select("Pick", [1, 2, 3], key="s"), {"s": "2"})
    assert r.value == 2
    assert 'value="2"' in r.html
    assert '<wa-option value="1" id="wa_s_0">1</wa-option>' in r.html


def test_select_with_labels_and_default(run):
    r = run(lambda: hs.wa.select("Pick", {"c": "Cat", "d": "Dog"}, "d"))
    assert r.value == "d"
    assert ">Dog</wa-option>" in r.html


def test_cleared_select_is_none(run):
    assert run(lambda: hs.wa.select("P", ["a"], "a", key="s"), {"s": ""}).value is None


def test_multiple_select(run):
    r = run(
        lambda: hs.wa.select("T", ["a", "b", "c"], key="m", multiple=True),
        {"m": ["a", "c"]},
    )
    assert r.value == ["a", "c"]
    assert r.html.count('selected=""') == 2
    assert "hs_multiple" in r.html
    assert run(lambda: hs.wa.select("T", ["a"], multiple=True)).value == []


def test_radio_group_uses_radios(run):
    r = run(lambda: hs.wa.radio_group("Size", ["S", "M"], "M"))
    assert r.value == "M"
    assert r.html.count("<wa-radio ") == 2 and 'value="M"' in r.html


def test_tag_input(run):
    r = run(lambda: hs.wa.tag_input("Tags", ["x", "y"]))
    assert r.value == ["x", "y"] and 'value="x, y"' in r.html
    r = run(lambda: hs.wa.tag_input("Tags", key="t"), {"t": ["a"]})
    assert r.value == ["a"]


def test_button_is_one_shot_without_name(run):
    session = {"b": "true"}
    r = run(lambda: hs.wa.button("Go", key="b", variant="brand"), session)
    assert r.value is True and session["b"] is False
    assert "new_value=true" in r.html and "name=" not in r.html
    assert run(lambda: hs.wa.button("Go", key="b"), session).value is False


def test_menu_is_one_shot(run):
    session = {"m": "Share"}
    r = run(lambda: hs.wa.menu("Act", ["Copy", "Share"], key="m"), session)
    assert r.value == "Share" and session["m"] is None
    assert 'hx-trigger="wa-select"' in r.html
    assert r.html.count("<wa-dropdown-item") == 2
    assert run(lambda: hs.wa.menu("Act", ["Copy"], key="m"), session).value is None


def test_control_in_slot_keeps_slot_attribute(run):
    def script():
        with hs.wa.card():
            hs.wa.button("Save", slot="footer")

    r = run(script)
    assert re.search(
        r'<wa-button id="container_for_hs_main_0_0" [^>]*slot="footer"', r.html
    )


def test_raw_button_has_no_state(run):
    r = run(lambda: hs.wa.raw.button("Open", data_dialog="open d1"))
    assert "hx-post" not in r.html and 'data-dialog="open d1"' in r.html


def test_element_escape_hatch(run):
    r = run(lambda: hs.wa.element("wa-data-grid", "x", with_rows=3))
    assert '<wa-data-grid with-rows="3" id="wa_hs_main_0">x</wa-data-grid>' in r.html


def test_wa_tag_component_does_not_break_builder(run):
    r = run(lambda: (hs.wa.tag("t1"), hs.wa.select("S", ["a"])))
    assert "<wa-tag " in r.html and "<wa-option" in r.html


def test_works_on_placeholder(run):
    def script():
        p = hs.placeholder()
        hs.markdown("below")
        p.wa.badge("one")
        p.wa.badge("two")
        return p.wa.switch("On")

    r = run(script)
    assert ">one<" not in r.html and ">two<" not in r.html
    assert r.html.index("<wa-switch") < r.html.index("below")


def test_stepper_returns_active_step_and_marks_earlier_completed(run):
    steps = {"cart": "Cart", "ship": "Shipping", "pay": "Payment"}
    r = run(lambda: hs.wa.stepper(steps, key="c"))
    assert r.value == "cart" and 'active="cart"' in r.html
    assert 'hx-trigger="wa-step-change"' in r.html and "completed" not in r.html
    r = run(lambda: hs.wa.stepper(steps, key="c"), {"c": "pay"})
    assert r.value == "pay"
    assert '<wa-step name="cart" completed=""' in r.html
    assert '<wa-step name="ship" completed=""' in r.html
    assert '<wa-step name="pay" id=' in r.html
    r = run(lambda: hs.wa.stepper(steps, key="c"), {"c": "bogus"})
    assert r.value == "cart"  # unknown step names fall back


def test_stepper_keeps_original_values(run):
    r = run(lambda: hs.wa.stepper([1, 2, 3], key="n"), {"n": "2"})
    assert r.value == 2
