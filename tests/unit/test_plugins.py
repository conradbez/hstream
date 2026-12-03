"""Plugin API: namespaces, entry points, tag containers and page assets."""

from types import SimpleNamespace

import pytest

from hstream import (
    ComponentNamespace,
    component,
    component_wrapper,
    hs,
    plugins,
    register_namespace,
)
from hstream.components.components import Components


class Widgets(ComponentNamespace):
    @component_wrapper(tag="x-stars")
    def stars(self, label, default_value=3, key=None, **kwargs):
        self.page_asset('<script src="/stars.js"></script>')
        self.attr(("label", label), ("value", kwargs["value"]))
        return int

    def box(self, *args, **kwargs):
        return self.tag("x-box", *args, **kwargs)


@pytest.fixture
def widgets(monkeypatch):
    monkeypatch.setattr(plugins, "_namespaces", {})
    return register_namespace("widgets", Widgets())


def test_namespace_component_renders_as_its_own_element(run, widgets):
    r = run(lambda: hs.widgets.stars("Rate", key="r"), session={"r": "5"})
    assert r.value == 5
    assert '<x-stars id="container_for_r" label="Rate" value="5"></x-stars>' in r.html
    assert "<div" not in r.html


def test_namespace_default_value_and_structural_key(run, widgets):
    r = run(lambda: (hs.markdown("x"), hs.widgets.stars("Rate")))
    assert r.value[1] == 3
    assert 'id="container_for_hs_main_1"' in r.html


def test_page_asset_rendered_once_after_main(run, widgets):
    r = run(lambda: [hs.widgets.stars(f"S{i}") for i in range(3)])
    assert r.html.count('<script src="/stars.js"></script>') == 1
    assert r.html.index("</main>") < r.html.index("/stars.js")


def test_no_assets_without_components(run):
    r = run(lambda: hs.markdown("plain"))
    assert r.html.endswith("</main>")


def test_namespace_on_placeholder_replaces_slot_content(run, widgets):
    def script():
        p = hs.placeholder()
        hs.markdown("below")
        p.widgets.stars("A")
        p.widgets.stars("B")
        with p.widgets.box():
            hs.markdown("inside")

    r = run(script)
    assert 'label="A"' not in r.html and 'label="B"' not in r.html
    assert r.index("inside") < r.index("below")


def test_register_namespace_accepts_class_and_rejects_other(widgets):
    assert isinstance(register_namespace("w2", Widgets), Widgets)
    with pytest.raises(TypeError):
        register_namespace("w3", object())


def test_unknown_name_loads_plugins_once_then_raises(run, monkeypatch, widgets):
    calls = []
    monkeypatch.setattr(plugins, "_plugins_loaded", False)
    monkeypatch.setattr(plugins, "load_plugins", lambda: calls.append(1))
    with pytest.raises(AttributeError, match="no component 'nope'"):
        run(lambda: hs.nope)
    assert calls == [1]


def test_entry_points_are_imported_and_errors_logged(monkeypatch, caplog):
    loaded = []

    def good():
        loaded.append("good")

    def bad():
        raise ImportError("boom")

    eps = [
        SimpleNamespace(name="good", load=lambda: good),
        SimpleNamespace(name="bad", load=bad),
    ]
    import importlib.metadata

    monkeypatch.setattr(importlib.metadata, "entry_points", lambda group: eps)
    monkeypatch.setattr(plugins, "_plugins_loaded", False)
    monkeypatch.delenv("HSTREAM_DISABLE_PLUGINS", raising=False)
    plugins.load_plugins()
    plugins.load_plugins()  # second call is a no-op
    assert loaded == ["good"]
    assert "hstream plugin 'bad' failed to load" in caplog.text


def test_disable_plugins_env(monkeypatch):
    import importlib.metadata

    monkeypatch.setattr(
        importlib.metadata, "entry_points", lambda group: pytest.fail("loaded")
    )
    monkeypatch.setattr(plugins, "_plugins_loaded", False)
    monkeypatch.setenv("HSTREAM_DISABLE_PLUGINS", "1")
    plugins.load_plugins()


def test_plugin_component_found_after_lazy_load(run, monkeypatch):
    """A plugin registering a top-level @component during load_plugins()."""

    def load():
        plugins._plugins_loaded = True

        @component(name="late_widget")
        def _late(self, key=None, **kwargs):
            self.text("late")

    monkeypatch.setattr(plugins, "_plugins_loaded", False)
    monkeypatch.setattr(plugins, "load_plugins", load)
    try:
        r = run(lambda: hs.late_widget())
        assert "late" in r.html
    finally:
        delattr(Components, "late_widget")


def test_component_tag_and_name_options(run):
    @component(name="chip_widget", tag="span")
    def _chip(self, text, key=None, **kwargs):
        self.text(text)

    try:
        r = run(lambda: hs.chip_widget("hi", key="c"))
        assert '<span id="container_for_c">hi</span>' in r.html
    finally:
        delattr(Components, "chip_widget")


def test_namespace_importable_from_hstream(run, widgets):
    from hstream import widgets as imported

    assert imported is hs.widgets
    r = run(lambda: imported.stars("Rate", key="r"), session={"r": "4"})
    assert r.value == 4


def test_unknown_import_from_hstream_is_import_error(widgets):
    with pytest.raises(ImportError):
        from hstream import not_a_namespace  # noqa: F401


def test_submodule_import_does_not_load_plugins(monkeypatch):
    import importlib

    import hstream

    monkeypatch.setattr(plugins, "_plugins_loaded", False)
    monkeypatch.setattr(plugins, "load_plugins", lambda: pytest.fail("loaded"))
    monkeypatch.delattr(hstream, "uploads", raising=False)
    monkeypatch.delitem(__import__("sys").modules, "hstream.uploads", raising=False)
    importlib.import_module("hstream.uploads")
    from hstream import uploads  # noqa: F401
