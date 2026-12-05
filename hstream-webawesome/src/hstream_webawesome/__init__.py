"""Every Web Awesome component for HStream, as ``wa.*``.

::

    from hstream import hs, wa

    name = wa.input("Name", placeholder="Ada")
    if wa.switch("Shout"):
        name = name.upper()
    with wa.card():
        wa.callout(f"Hello {name}", variant="brand")

Installing the package is enough: ``from hstream import wa`` (or ``hs.wa``)
finds it through the ``hstream.components`` entry point. Import it (``import hstream_webawesome``)
only where entry points don't exist (the ``hstream build`` browser bundle).

Most of this package is generated from Web Awesome's ``custom-elements.json``
(``_generated.py``, by ``scripts/generate.py``). This module adds the parts
that need a person's judgement.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional, Tuple

from hstream import component_wrapper, register_namespace
from hstream.context import current_tree as _tree
from hstream.context import triggered_by
from hstream_webawesome._base import (
    CDN,
    Content,
    _options,
    _wa_tag,
    assets,
    post_url,
    to_number,
)
from hstream_webawesome._generated import (
    COMPONENTS,
    GeneratedRaw,
    GeneratedWebAwesome,
)
from hstream_webawesome._wa_version import WA_VERSION

__all__ = ["wa", "WebAwesome", "COMPONENTS", "WA_VERSION", "CDN", "assets"]


class WebAwesome(GeneratedWebAwesome):
    __doc__ = GeneratedWebAwesome.__doc__

    #: Every component as a plain element without session state.
    raw = GeneratedRaw()

    # -- hand-tuned controls ----------------------------------------------

    @component_wrapper(tag="wa-slider")
    def slider(
        self,
        label: Content = None,
        default_value: Any = None,
        *,
        key: Optional[str] = None,
        min: Optional[float] = None,
        max: Optional[float] = None,
        step: Optional[float] = None,
        range: Optional[bool] = None,
        hint: Optional[str] = None,
        **attrs: Any,
    ) -> Any:
        """A slider; ``range=True`` gives two thumbs and returns ``(low, high)``.

        ``<wa-slider>``: https://webawesome.com/docs/components/slider

        Other keyword arguments (``with_markers=True``, ``with_tooltip=True``,
        ``orientation="vertical"``, ...) become attributes.

        Returns: the number, or a ``(low, high)`` tuple when ``range=True``.
        Before the user moves it: ``default_value``, else ``min`` (or 0); for a
        range, ``default_value`` or ``(min, max)``.
        """
        low_bound = 0 if min is None else min
        high_bound = 100 if max is None else max
        common = {"min": min, "max": max, "step": step, "hint": hint}
        if not range:
            fallback = low_bound if default_value is None else default_value
            return self._control(
                "number", common, attrs, key=key, label=label, default_value=fallback
            )

        self._ensure_assets()
        stored = attrs.pop("value", None)
        fallback = tuple(default_value) if default_value else (low_bound, high_bound)

        def parse(value) -> Tuple[Any, Any]:
            if isinstance(value, str) and "," in value:
                low, high = value.split(",", 1)
                return (to_number(low, fallback[0]), to_number(high, fallback[1]))
            if isinstance(value, (list, tuple)) and len(value) == 2:
                return (
                    to_number(value[0], fallback[0]),
                    to_number(value[1], fallback[1]),
                )
            return fallback

        low, high = parse(stored)
        # A range slider's form value is two entries; post them as one
        # "low,high" string (an HTTP client can send that directly).
        _tree().attr(
            ("hx-post", post_url(key)),
            ("hx-trigger", "change"),
            ("hx-vals", 'js:{new_value: this.minValue + "," + this.maxValue}'),
            *self._attrs(
                {
                    **common,
                    "range": True,
                    "min-value": low,
                    "max-value": high,
                    "label": None if label is None else str(label),
                },
                attrs,
            ),
        )
        return parse

    @component_wrapper(tag="wa-dropdown")
    def menu(
        self,
        label: Content,
        items: Iterable[Any],
        *,
        key: Optional[str] = None,
        variant: Optional[str] = None,
        appearance: Optional[str] = None,
        placement: Optional[str] = None,
        **attrs: Any,
    ) -> Any:
        """A button that opens a menu; returns the item picked, once.

        ``<wa-dropdown>``: https://webawesome.com/docs/components/dropdown

        ``items`` is a list of values, ``(value, label)`` pairs or a
        ``{value: label}`` dict. Like ``hs.button``, the result is the picked
        item on the run the pick triggers and ``None`` on every other run::

            action = wa.menu("Actions", ["Copy", "Delete"])
            if action == "Delete":
                ...
        """
        self._ensure_assets()
        attrs.pop("value", None)  # the value arrives through the returned lambda
        pairs = _options(items)
        by_text = {str(v): v for v, _ in pairs}
        picked = triggered_by() == key  # one-shot: only on the pick's own run
        _tree().attr(
            ("hx-post", post_url(key)),
            ("hx-trigger", "wa-select"),
            ("hx-vals", "js:{new_value: ctx.sourceEvent.detail.item.value}"),
            *self._attrs({"placement": placement}, attrs),
        )
        button = {"variant": variant, "appearance": appearance, "with-caret": True}
        with _wa_tag("wa-button", ("slot", "trigger"), *self._attrs(button, {})):
            self._content(label)
        for value, text in pairs:
            with _wa_tag("wa-dropdown-item", ("value", str(value))):
                _tree().text(str(text))
        return lambda v: (
            None if not picked or v in (None, "") else by_text.get(str(v), v)
        )

    @component_wrapper(tag="wa-stepper")
    def stepper(
        self,
        steps: Iterable[Any],
        default_value: Any = None,
        *,
        key: Optional[str] = None,
        clickable: Optional[bool] = None,
        linear: Optional[bool] = None,
        orientation: Optional[str] = None,
        label: Optional[str] = None,
        mark_completed: bool = True,
        **attrs: Any,
    ) -> Any:
        """Steps through a process; returns the active step.

        ``<wa-stepper>``: https://webawesome.com/docs/components/stepper

        ``steps`` is a list of values, ``(value, label)`` pairs or a
        ``{value: label}`` dict. The active step starts as ``default_value``
        (else the first) and changes when the user clicks a step
        (``clickable=True``) or presses a button the browser handles alone,
        ``wa.raw.button("Continue", data_stepper=f"next container_for_{key}")``
        (``previous``, ``goto <id> <step>`` work the same). Steps before the
        active one are marked completed unless ``mark_completed=False``::

            step = wa.stepper(["Cart", "Shipping", "Payment"], key="checkout")
            if step == "Cart":
                ...

        Each step is a ``<wa-step>``; for icons or descriptions build one with
        ``wa.raw.stepper`` / ``wa.step`` instead (no session state).
        """
        self._ensure_assets()
        stored = attrs.pop("value", None)
        pairs = _options(steps)
        by_name = {str(v): v for v, _ in pairs}
        fallback = (
            default_value
            if default_value is not None
            else (pairs[0][0] if pairs else None)
        )

        def parse(value):
            return (
                by_name.get(str(value), fallback)
                if value not in (None, "")
                else fallback
            )

        active = parse(stored)
        _tree().attr(
            ("hx-post", post_url(key)),
            ("hx-trigger", "wa-step-change"),
            ("hx-vals", "js:{new_value: ctx.sourceEvent.detail.name}"),
            *self._attrs(
                {
                    "active": None if active is None else str(active),
                    "clickable": clickable,
                    "linear": linear,
                    "orientation": orientation,
                    "label": label,
                },
                attrs,
            ),
        )
        names = [str(v) for v, _ in pairs]
        position = names.index(str(active)) if str(active) in names else 0
        for i, (value, text) in enumerate(pairs):
            done = mark_completed and i < position
            with _wa_tag(
                "wa-step",
                ("name", str(value)),
                *([("completed", "")] if done else []),
            ):
                _tree().text(str(text))
        return parse


wa = register_namespace("wa", WebAwesome())
