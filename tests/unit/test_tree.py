"""RenderTree, Slot, placeholders, hs.html and context isolation (T-TREE-*, T-NAV-*, T-CONC-02)."""

import re
import threading

import pytest

from hstream import hs
from hstream.context import current_tree, run_context
from hstream.tree import RenderTree


def main_html(html):
    return html.split('id="hs-content">', 1)[1]


def test_render_is_the_main_region(run):
    html = run(lambda: hs.markdown("hi")).html
    assert html.startswith('<main class="container" id="hs-content">')
    assert html.endswith("</main>")
    assert "hs-nav" not in html
    assert "hi" in main_html(html)


def test_placeholder_overwrite_replaces_content(run):  # T-TREE-01
    def script():
        p = hs.placeholder()
        p.markdown("AAA")
        p.markdown("BBB")

    r = run(script)
    assert "AAA" not in r.html
    assert r.html.count('id="hs_main_0"') == 1
    assert 'id="container_for_hs_main_0_0"><p>BBB</p>' in r.html


def test_repeated_overwrites_keep_a_stable_id(run):  # T-TREE-02
    def script():
        p = hs.placeholder()
        for i in range(5):
            p.markdown(f"value-{i}")

    r = run(script)
    assert "value-4" in r.html
    assert not re.search(r"value-[0-3]", r.html)
    assert "container_for_hs_main_0_0" in r.html
    assert "container_for_hs_main_0_1" not in r.html


def test_out_of_order_fill(run):  # T-TREE-03
    def script():
        top = hs.placeholder()
        hs.markdown("Middle")
        top.markdown("Top")

    r = run(script)
    assert r.index("Top") < r.index("Middle")


def test_with_placeholder_holds_several_items_and_replaces_them(run):  # T-TREE-04
    def script():
        p = hs.placeholder()
        with p:
            hs.markdown("one")
            hs.markdown("two")
        first = current_tree().render()
        with p:
            hs.markdown("three")
        return first

    r = run(script)
    assert r.value.index("one") < r.value.index("two")
    assert "one" not in r.html and "two" not in r.html
    assert "three" in r.html


def test_clear_empties_then_refills(run):  # T-TREE-05
    def script():
        p = hs.placeholder()
        p.markdown("Temp")
        p.clear()
        cleared = current_tree().render()
        p.markdown("Back")
        return cleared

    r = run(script)
    assert "Temp" not in r.value
    assert '<div id="hs_main_0"></div>' in r.value
    assert "Back" in r.html and "Temp" not in r.html


def test_empty_placeholder_renders_an_empty_div(run):  # T-TREE-06
    r = run(lambda: hs.placeholder())
    assert '<div id="hs_main_0"></div>' in r.html
    assert "None" not in r.html


def test_placeholder_inside_html_tag_stays_inside(run):  # T-TREE-07
    def script():
        with hs.html("section"):
            p = hs.placeholder()
        hs.markdown("after")
        p.markdown("Inside")

    r = run(script)
    section = re.search(r"<section>(.*)</section>", r.html).group(1)
    assert "Inside" in section
    assert "after" not in section


def test_nested_placeholders(run):  # T-TREE-08
    def script():
        p1 = hs.placeholder()
        with p1:
            p2 = hs.placeholder()
            hs.markdown("Sibling")
        p2.markdown("Inner")
        filled = current_tree().render()
        p1.clear()
        return filled

    r = run(script)
    assert r.value.index("Inner") < r.value.index("Sibling")
    assert "Inner" not in r.html and "Sibling" not in r.html


def test_structural_ids_in_loops(run):  # T-TREE-09
    def script():
        for i in range(3):
            hs.text_input(f"Row {i}")

    r = run(script)
    ids = re.findall(r'component_id=(\w+)"', r.html)
    assert ids == ["hs_main_0", "hs_main_1", "hs_main_2"]
    assert "Duplicate" not in r.html


def test_structural_ids_are_deterministic_across_runs(run):
    def script():
        with hs.html("article"):
            hs.text_input("a")
            with hs.grid():
                hs.checkbox("b")

    assert run(script).html == run(script).html
    assert "component_id=hs_main_0_1_0" in run(script).html


def test_duplicate_explicit_key_renders_error_card(run):  # T-TREE-10
    def script():
        hs.markdown("x", key="dup")
        hs.markdown("y", key="dup")

    r = run(script)
    assert "Duplicate component keys: dup" in r.html


def test_overwriting_a_placeholder_is_not_a_duplicate(run):
    def script():
        p = hs.placeholder()
        p.text_input("a", key="same")
        p.text_input("b", key="same")

    assert "Duplicate" not in run(script).html


def test_explicit_key_overrides_structural_key(run):
    r = run(lambda: hs.text_input("Name", key="name"))
    assert "component_id=name" in r.html
    assert 'id="container_for_name"' in r.html


def test_nav_renders_inline_where_called(run):  # T-NAV-01 (unit side)
    def script():
        hs.markdown("body")
        return hs.nav(["Home", "About"])

    r = run(script)
    html = main_html(r.html)
    assert html.index("body") < html.index("<nav>") < html.index("Home")
    assert 'id="container_for_hs_main_1"' in html
    assert "hyperscript" not in r.html and "display:none" not in r.html
    assert r.value is None


def test_nav_returns_and_marks_the_selected_item(run):
    r = run(lambda: hs.nav(["Home", "About"], key="nav"), session={"nav": "About"})
    assert r.value == "About"
    assert re.search(r'new_value=About" aria-current="page">About</a>', r.html)


def test_out_of_order_header_via_placeholder(run):  # T-NAV-04
    def script():
        header = hs.placeholder()
        hs.nav(["Home"])
        items = ["a", "b", "c"]
        for item in items:
            hs.markdown(item)
        header.markdown(f"COUNT={len(items)}")

    html = run(script).html
    assert html.index("COUNT=3") < html.index("<nav>")


def test_nav_bar_renders_where_called(run):  # T-NAV-03
    def script():
        hs.markdown("before")
        with hs.nav_bar:
            hs.markdown("**Brand**")
            page = hs.nav(["Home"])
        hs.markdown("after")
        return page

    r = run(script)
    html = main_html(r.html)
    assert html.index("before") < html.index('<nav class="hs-nav-bar">')
    assert (
        html.index("<strong>Brand</strong>") < html.index("Home") < html.index("after")
    )
    assert r.value is None


def test_nav_bar_on_a_placeholder_renders_there(run):  # T-NAV-04
    def script():
        header = hs.placeholder()
        hs.markdown("body")
        with header.nav_bar:
            hs.markdown("TOP")
        with header.nav_bar:  # a placeholder still replaces what it held
            hs.markdown("TOP2")

    html = main_html(run(script).html)
    assert html.startswith('<div id="hs_main_0"><nav class="hs-nav-bar">')
    assert html.index("TOP2") < html.index("body")
    assert "TOP<" not in html and html.count("<nav") == 1


def test_nav_with_function_items(run):  # T-NAV-06
    def custom():
        hs.markdown("CUSTOM")

    r = run(lambda: hs.nav([custom, "Home"]))
    assert r.html.index("CUSTOM") < r.html.index("Home")


def test_no_nav_when_not_called(run):  # T-NAV-05 (unit side)
    assert "<nav" not in run(lambda: hs.markdown("x")).html


def test_hs_outside_a_run_raises_clear_error():
    with pytest.raises(RuntimeError, match="No HStream script run is active"):
        hs.markdown("x")


def test_context_is_reset_after_exception():  # T-CONC-02 (unit side)
    tree = RenderTree()
    with pytest.raises(ZeroDivisionError):
        with run_context(tree, {}):
            hs.markdown("before")
            _ = 1 / 0
    with pytest.raises(RuntimeError):
        current_tree()
    assert "before" in tree.render()


def test_context_is_isolated_between_threads():
    barrier = threading.Barrier(2)
    results = {}

    def worker(name):
        tree = RenderTree()
        with run_context(tree, {}):
            barrier.wait()
            for _ in range(50):
                hs.markdown(name)
        results[name] = tree.render()

    threads = [threading.Thread(target=worker, args=(n,)) for n in ("alpha", "beta")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert "beta" not in results["alpha"] and "alpha" not in results["beta"]
    assert results["alpha"].count("alpha") == 50
