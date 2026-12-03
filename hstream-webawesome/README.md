# hstream-webawesome

Every [Web Awesome](https://webawesome.com) component (78 of them, Web Awesome
3.15.0) for [HStream](../README.md) apps, as `wa.*`.

```bash
pip install "hstream[webawesome]"
```

```python
from hstream import hs, wa

name = wa.input("Your name", placeholder="Ada")
if wa.switch("Shout"):
    name = name.upper()

with wa.card():
    wa.callout(f"Hello, {name or 'stranger'}!", variant="brand")
    if wa.button("Save", variant="brand", slot="footer"):
        wa.badge("Saved", variant="success")
```

`from hstream import wa` finds the package through its `hstream.components`
entry point (no `import hstream_webawesome` needed). `hs.wa` is the same
object, so `hs.wa.input(...)` works too, and so does `p.wa.input(...)` on a
placeholder. Web Awesome's theme and loader come from its CDN, and only on
pages that use a `wa` component. A fuller demo is in
[`examples/showcase.py`](examples/showcase.py)
(`hstream run examples/showcase.py`).

## Form controls

Form controls work like HStream's built-ins: they return their current value,
and every change reruns the script. Each is its own element (`<wa-input
id="container_for_<key>">`, with no wrapping `<div>`), so it can sit directly
in a `wa-button-group` or take `slot="footer"`.

| Component | Returns |
| :--- | :--- |
| `wa.input(label, default_value=None)`, `textarea`, `color_picker`, `time_input`, `known_date`, `otp_input` | `str` (`""` when empty) |
| `wa.number_input(label, default_value=None)`, `rating` | `int`/`float` |
| `wa.slider(label, default_value=None, min=, max=, step=)` | number; `range=True` returns `(low, high)` |
| `wa.checkbox(label, default_value=False)`, `switch` | `bool` |
| `wa.select(label, options, default_value=None)`, `radio_group` | the chosen option (the original object); `select(..., multiple=True)` returns a list |
| `wa.tag_input(label, default_value=None)` | `list` of tags |
| `wa.button(label)` | `True` on the run its click triggers, else `False` |
| `wa.menu(label, items)` | the picked item on the run the pick triggers, else `None` |
| `wa.stepper(steps, default_value=None, clickable=, linear=)` | the active step; steps before it are marked completed. Move it with `wa.raw.button("Next", data_stepper="next container_for_<key>")` (`previous`, `goto <id> <step>`) |

`options`/`items` are a list of values, `(value, label)` pairs, or a
`{value: label}` dict. Pass `key="..."` to pin a control's session key, as
with any HStream component.

Every Web Awesome attribute is a keyword argument with its Python name and
type (`with_clear=True`, `appearance="filled"`, `size="s"`); the docstrings
come from Web Awesome's own docs. Anything else (`klass="..."`, `style=`,
`data_dialog="open d1"`) becomes an attribute, `_` turned into `-`.

## Everything else

The other components render plain elements. Use the result with `with` for
children, or pass text (or a function that renders) as the first argument:

```python
with wa.tab_group():
    wa.tab("General", panel="general", slot="nav")
    wa.tab("Advanced", panel="advanced", slot="nav")
    with wa.tab_panel(name="general"):
        hs.markdown("General settings")
    wa.tab_panel("Advanced settings", name="advanced")

with wa.details(summary="More"):
    wa.icon(name="star")
```

State the browser owns stays put across reruns: a `wa-details` the user
opened stays open, and so does the tab they picked, even though each
interaction re-renders the page. (HStream's page applies a changed attribute
to a custom element only when the *server's* value changed since it last sent
it; see "Custom elements" in HStream's architecture.md.)

Also on `wa`:

- `wa.raw.<name>(...)`: any component as a plain element without session
  state, e.g. a button the browser handles alone:
  `wa.raw.button("Open", data_dialog="open settings")` next to
  `with wa.dialog(id="settings", label="Settings"): ...`.
- Layout components that keep their state in the browser, such as
  `with wa.split_panel(position=30):` (children with `slot="start"` /
  `slot="end"`): a dragged divider stays where the user left it.
- `wa.element(tag, content=None, **attrs)`: a tag this package doesn't
  know (a newer Web Awesome release, Pro components).
- `wa.theme("awesome")`: another free theme (`default`, `awesome`,
  `shoelace`), called at the top of the script.

## Over plain HTTP (agents, curl)

Controls carry the same contract as HStream's built-ins: an `hx-post` URL and
`name="new_value"`. To set one, `POST /set_component_value?component_id=<key>`
with `new_value=...`; buttons carry `&new_value=true` in their URL. Lists
(`multiple` selects, tag inputs) send each value as `new_value` plus
`hs_multiple=1`; a range slider sends `new_value=low,high`; a menu sends the
picked item as `new_value`. The browser computes the last two with htmx
`js:` values, which an HTTP client doesn't run: it just sends the value.

## In the browser build

`hstream build app.py` bundles installed component packages into the site, so
`wa` works under Pyodide too.

## How it's made: generated, then tuned

[`scripts/generate.py`](scripts/generate.py) reads Web Awesome's
`custom-elements.json` (from the npm release) and writes
[`_generated.py`](src/hstream_webawesome/_generated.py): one method per
component with typed keyword arguments and a docstring. A component with a
`name` attribute and a `change` event is a form control; its value type comes
from a short table in the generator (or is guessed for a control the table
doesn't list yet; the script prints those). Hand-written code does the rest:

- [`_base.py`](src/hstream_webawesome/_base.py): how elements and each kind
  of control render and parse values, assets, stable ids.
- [`__init__.py`](src/hstream_webawesome/__init__.py): components that need
  more than the generic treatment (range slider, `menu`).

To move to a new Web Awesome release:

```bash
cd hstream-webawesome
python scripts/generate.py --version 3.16.0   # downloads it, rewrites _generated.py and _wa_version.py
pytest                                        # the browser test needs network access
```

CI regenerates from the pinned version and fails if `_generated.py` differs.

Web Awesome is MIT licensed (Pro components and themes are paid and not
included).
