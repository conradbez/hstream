"""Hand-written runtime the generated components call into (``wa.*``).

``_generated.py`` (made by ``scripts/generate.py`` from Web Awesome's
``custom-elements.json``) holds one thin method per component: its signature,
docstring and which of the helpers below renders it. Everything that decides
*how* a component behaves in HStream lives here:

* :meth:`WebAwesomeBase._element` renders a plain element (cards, badges,
  icons, layout): a ``TagContext`` you can use with ``with``.
* :meth:`WebAwesomeBase._control` renders a form control bound to the session
  (inside ``@component_wrapper(tag=...)``, so the control *is* the component
  container, with no extra ``<div>``). ``kind`` picks how its value is sent
  and parsed: ``text``, ``number``, ``bool``, ``choice``, ``list``,
  ``action``.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, Optional, Union
from urllib.parse import quote

from hstream import ComponentNamespace
from hstream.context import current_session, current_tree
from hstream.context import current_tree as _tree  # builder calls (see below)
from hstream_webawesome._wa_version import WA_VERSION

CDN = f"https://ka-f.webawesome.com/webawesome@{WA_VERSION}"

Content = Union[str, int, float, Callable[[], Any], None]

# Pico spaces native form fields; give Web Awesome's the same rhythm.
_SPACING_CSS = (
    "<style>#hs-content :is(wa-input, wa-textarea, wa-select, wa-slider,"
    " wa-radio-group, wa-checkbox-group, wa-checkbox, wa-switch, wa-rating,"
    " wa-tag-input, wa-color-picker, wa-number-input, wa-time-input,"
    " wa-otp-input, wa-known-date, wa-callout, wa-card, wa-details,"
    " wa-tab-group, wa-progress-bar):not(:last-child)"
    " { display: block; margin-block-end: var(--pico-spacing, 1rem); }"
    " #hs-content :is(wa-checkbox, wa-switch, wa-rating) { width: fit-content; }"
    " #hs-content > :is(wa-button, wa-dropdown, wa-button-group)"
    " { margin-block-end: var(--pico-spacing, 1rem); }"
    "</style>"
)


def assets(theme: str = "default") -> list:
    """The ``<link>``/``<script>``/``<style>`` tags Web Awesome needs on a page."""
    return [
        f'<link rel="stylesheet" href="{CDN}/styles/themes/{theme}.css" />',
        f'<script type="module" src="{CDN}/webawesome.loader.js"></script>',
        _SPACING_CSS,
    ]


def _wa_tag(tag: str, *attrs):
    """``tree.tag`` that gives the element a stable id from its tree path.

    Some components give themselves an id when they have none (``wa-tab-1``).
    htmx's morph only pairs an element that has an id with a new one of the
    same id, so those elements would be replaced on every interaction, losing
    their state (which tab is active). A server-side id, the same on every
    run, keeps them paired, and the component keeps the id it was given.
    """
    context = _tree().tag(tag, *attrs)
    node = context.node
    if "id" not in node.attrs:
        node.attrs["id"] = f"wa_{node.path}"
    return context


def attr_name(python_name: str) -> str:
    """``with_clear`` -> ``with-clear``; ``klass``/``class_`` -> ``class``."""
    if python_name in ("klass", "class_", "_class"):
        return "class"
    return python_name.rstrip("_").replace("_", "-")


def attr_value(value: Any) -> Optional[str]:
    """HTML attribute text: ``True`` -> present, ``False``/``None`` -> absent."""
    if value is None or value is False:
        return None
    if value is True:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(str(v) for v in value)
    return str(value)


def to_number(value: Any, default: Any) -> Any:
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    for cast in (int, float):
        try:
            return cast(value)
        except (TypeError, ValueError):
            pass
    return default


def to_list(value: Any) -> list:
    if isinstance(value, (list, tuple)):
        return list(value)
    return [] if value in (None, "") else [value]


def post_url(key: str, new_value: Any = None) -> str:
    url = f"/set_component_value?component_id={quote(str(key))}"
    if new_value is not None:
        url += f"&new_value={quote(str(new_value))}"
    return url


def _options(options: Union[Iterable, Dict, None]) -> list:
    """``[(value, label), ...]`` from a list of values or a ``{value: label}``."""
    if options is None:
        return []
    if isinstance(options, dict):
        return list(options.items())
    pairs = []
    for option in options:
        if isinstance(option, tuple) and len(option) == 2:
            pairs.append(option)
        else:
            pairs.append((option, option))
    return pairs


class WebAwesomeBase(ComponentNamespace):
    """Shared helpers for ``hs.wa``. Generated methods call these.

    Helpers render through the tree (``_tree().tag``) instead of the inherited
    ``self.tag``/``self.text``: Web Awesome has components with those names
    (``<wa-tag>``), and the generated ``hs.wa.tag(...)`` replaces them.
    """

    # -- page setup ------------------------------------------------------

    def _ensure_assets(self) -> None:
        theme = getattr(current_tree(), "hs_wa_theme", "default")
        for html in assets(theme):
            _tree().add_asset(html)

    def theme(self, name: str = "default") -> None:
        """Use another free Web Awesome theme (``default``, ``awesome`` or
        ``shoelace``). Call it at the top of the script, before any
        ``hs.wa`` component: it applies to the run it is called in."""
        current_tree().hs_wa_theme = name

    # -- plain elements --------------------------------------------------

    def _attrs(self, attrs: Dict[str, Any], extra: Dict[str, Any]) -> list:
        """Attribute tuples from generated (HTML-named) and user (Python-named)
        keyword arguments, dropping unset ones."""
        pairs = [(name, attr_value(v)) for name, v in attrs.items()]
        pairs += [(attr_name(name), attr_value(v)) for name, v in extra.items()]
        return [(name, v) for name, v in pairs if v is not None]

    def _content(self, content: Content) -> None:
        if content is None:
            return
        if callable(content):
            content()
        else:
            _tree().text(str(content))

    def _element(
        self,
        tag: str,
        content: Content,
        attrs: Dict[str, Any],
        extra: Dict[str, Any],
    ):
        """A plain Web Awesome element; use the result with ``with``."""
        self._ensure_assets()
        context = _wa_tag(tag, *self._attrs(attrs, extra))
        if content is not None:
            with context:
                self._content(content)
        return context

    def element(self, tag: str, content: Content = None, **attrs):
        """Any element, with Python-named attributes (``with_clear=True``).

        For tags this package doesn't know yet (newer Web Awesome versions,
        Pro components): ``with wa.element("wa-data-grid", rows=10): ...``.
        """
        return self._element(tag, content, {}, attrs)

    # -- stateful controls -----------------------------------------------

    def _control(
        self,
        kind: str,
        attrs: Dict[str, Any],
        extra: Dict[str, Any],
        *,
        key: str,
        label: Content = None,
        label_attr: bool = True,
        default_value: Any = None,
        options: Any = None,
        option_tag: str = "wa-option",
    ) -> Callable[[Any], Any]:
        """Render a form control into the open component container.

        Runs inside ``@component_wrapper(tag=...)``: the container *is* the
        control, so this only sets attributes and children. Returns the
        function that turns the stored session value into the Python value.
        """
        self._ensure_assets()
        value = extra.pop("value", None)
        attrs = dict(attrs)
        hx = [("hx-post", post_url(key))]
        children: Callable[[], None] = lambda: None  # noqa: E731

        if label is not None and label_attr:
            attrs["label"] = str(label)

        if kind == "action":
            # One-shot, like hs.button: True on the run its click triggers.
            hx = [("hx-post", post_url(key, "true"))]
            session = current_session()
            if session.get(key) in (True, "true", "True"):
                session[key] = False
            parse = lambda v: v in (True, "true", "True")  # noqa: E731

        elif kind == "bool":
            # A checked control sends its value ("true"); an unchecked one
            # sends nothing, so the URL's new_value=false is used instead.
            hx = [("hx-post", post_url(key, "false")), ("hx-trigger", "change")]
            parse = lambda v: str(v).lower() == "true"  # noqa: E731
            attrs["value"] = "true"
            attrs["checked"] = parse(value)

        elif kind == "number":
            hx.append(("hx-trigger", "change"))
            parse = lambda v: to_number(v, default_value)  # noqa: E731
            current = parse(value)
            attrs["value"] = current

        elif kind == "choice":
            hx.append(("hx-trigger", "change"))
            pairs = _options(options)
            multiple = bool(attrs.get("multiple"))
            by_text = {str(v): v for v, _ in pairs}
            if multiple:
                hx.append(("hx-vals", '{"hs_multiple": "1"}'))
                chosen = {str(v) for v in to_list(value)}

                def parse(v):
                    return [by_text.get(str(x), x) for x in to_list(v)]

            else:
                chosen = {str(value)} if value not in (None, "") else set()
                attrs["value"] = None if not chosen else str(value)

                def parse(v):
                    return None if v in (None, "") else by_text.get(str(v), v)

            def children():
                # A single choice is the group's value= attribute; a multiple
                # select marks each chosen option instead.
                for v, text in pairs:
                    selected = multiple and str(v) in chosen
                    flags = [("selected", "")] if selected else []
                    with _wa_tag(option_tag, ("value", str(v)), *flags):
                        _tree().text(str(text))

        elif kind == "list":
            hx += [("hx-trigger", "change"), ("hx-vals", '{"hs_multiple": "1"}')]
            parse = to_list
            delimiter = attrs.get("delimiter") or ","
            attrs["value"] = (delimiter[0] + " ").join(
                str(v) for v in parse(value)
            ) or None

        else:  # "text"
            hx.append(("hx-trigger", "change"))
            parse = lambda v: "" if v is None else str(v)  # noqa: E731
            attrs["value"] = parse(value)

        if kind != "action":
            # (An action's value is in its URL; a name would also post the
            # button's empty value=, which the server reads first.)
            attrs.setdefault("name", "new_value")
        _tree().attr(*hx, *self._attrs(attrs, extra))
        if label is not None and not label_attr:
            self._content(label)
        children()
        return parse
