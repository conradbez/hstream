# Components

Every component is a method on `hs` (`from hstream import hs`). Input
components return their current value; each user interaction reruns the whole
script top to bottom with the new value.

## Keys

Every component gets a key, used for its session value and its HTML ids
(`<div id="container_for_<key>">`).

- Without `key=`, the key is the component's **position** in the page:
  `hs_main_0`, `hs_main_1`, ... (`hs_main_2_0` for the first child of the third
  item). Loops and helper functions get distinct
  keys automatically.
- Pass `key="..."` to pin it. Do this for inputs whose position changes, for
  example below an `if` that sometimes renders something, or the input loses
  its value when the content above it changes.
- Two components with the same explicit key show a "Duplicate component keys"
  error card.

## Output

| Component | Description |
| :--- | :--- |
| `hs.markdown(text)` | Renders Markdown (inline HTML allowed). Non-strings are converted with `str()`. |
| `hs.pyplot(fig, height="200px")` | A matplotlib figure as an inline PNG. |
| `hs.write_dataframe(df, striped=False)` | A pandas DataFrame as a Pico-styled `<table>`. |
| `hs.set_primary_color(color="orange", color_intensity=500, attribute_to_style="primary-background", for_theme="light")` | Overrides a Pico CSS colour variable. |

## Inputs

| Component | Returns |
| :--- | :--- |
| `hs.text_input(label, default_value="", placeholder=None)` | `str` (posted on change / Enter). Clearing the box returns `""`. |
| `hs.number_input(label, default_value=0)` | `int` or `float`; `default_value` when the box is empty. |
| `hs.slider(label, minValue, maxValue, default_value=None)` | `int`/`float`; starts at `minValue` when no default is given. The current value is shown at the end of the label (updated while dragging). |
| `hs.select_box(options, default_value=None, title=None)` | The selected option (the original object, not its string). |
| `hs.multiselect(options, default_value=None)` | `list` of checked options; `[]` when none are checked. Selected options show as chips; the "Apply" button submits. |
| `hs.checkbox(label, default_value=False)` | `bool`. |
| `hs.button(label, full_width=False)` | `True` only on the run triggered by the click, `False` otherwise. `full_width=True` stretches it across its container; inside `hs.grid()` it fills its column by default. |
| `hs.file_upload(label, accept="*")` | The uploaded file's path, e.g. `tmp/3f2a…/data.csv` (pass it to `open()` / `pd.read_csv()`), or `None`. Each session's uploads go in their own folder under `./tmp/`, and only that folder's files are returned. Shows a Remove button once a file is uploaded. |
| `hs.screenshot(label="Take screenshot", target="#hs-content", preview=True)` | Path of the latest screenshot (a PNG in the session's `./tmp/` folder), or `None`. A button: the browser draws `target` (a CSS selector: `"#container_for_<key>"` for one component, or an element made with `hs.html("section", id="report")`) and posts it like an upload. The button itself is left out; `<model-viewer>` and Babylon viewers from `hstream[3d]` are captured too. Uses [modern-screenshot](https://github.com/qq15725/modern-screenshot) from a CDN, only on pages that use it. |

## Layout

### `hs.html(tag, *attrs, **kwargs)` and `hs.grid()`

Raw HTML elements as context managers. Attributes are `("name", "value")`
tuples or keyword arguments (`klass=` for `class`):

```python
with hs.html("section", ("style", "width: 50%")):
    hs.markdown("Inside a section")

with hs.grid():  # Pico CSS columns
    hs.markdown("Left")
    hs.markdown("Right")
```

`hs.tag`, `hs.stag`, `hs.text`, `hs.line`, `hs.asis` and `hs.attr` give the
same yattag-style API that custom components use (`hs.doc` is an alias for
`hs`, so `hs.doc.tag` also works).

### `hs.placeholder()`

Reserves a spot in the page and returns a handle to fill it later. Any `hs`
method called on the handle renders into the spot, **replacing** what it held:

```python
status = hs.placeholder()  # reserved at the top
hs.markdown("Working...")
status.markdown("Step 1")
status.markdown("Done")  # replaces "Step 1", still at the top

with status:  # several items, replacing the previous content
    hs.markdown("Result")
    hs.button("Again")

status.clear()  # empty it
```

A placeholder created inside `with hs.html(...)` stays inside that element even
when filled after the block ends. `hs.empty()` is an alias.

Because a request renders once, at the end of the script, a placeholder shows
its final content: `status.markdown("Step 1"); time.sleep(3); status.markdown("Step 2")`
shows the spinner for three seconds and then "Step 2".

## State and caching

Every interaction reruns the whole script, so plain variables start over and
slow work runs again. Two helpers keep values between runs.

### `hs.state`

A dict that keeps its values for the session (until a fresh visit, `GET /`):

```python
hs.state.setdefault("count", 0)
if hs.button("Add one"):
    hs.state["count"] += 1
hs.markdown(f"Clicked {hs.state.count} times")
```

`hs.state["x"]` and `hs.state.x` both work, as do `get`, `setdefault`, `pop`,
`in` and `del`. Values travel in the page's signed `hs_state` token beside
component values, so they must be JSON-serialisable (anything else raises
`TypeError` when assigned), and each tab has its own. In-place changes such
as `hs.state["items"].append(x)` are kept. The token is sent with every
request, so keep big data in `@hs.cache` instead.

### `@hs.cache`

Memoizes a function: the same arguments return the stored result instead of
calling it again, across reruns and across every session in the process.

```python
@hs.cache
def load(path):
    return pd.read_csv(path)


@hs.cache(ttl=600, max_entries=32)  # seconds; least recently used dropped
def forecast(city):
    return requests.get(URL, params={"q": city}).json()
```

- The key is the function's source plus its arguments (pickled, or their
  `repr`). Editing the function starts a fresh cache. Globals it reads are
  not in the key: pass them as arguments.
- Results are shared by every user, not copied: don't mutate them.
- Calls that raise are not cached. `load.clear()` forgets one function's
  results, `hs.cache.clear()` every result.
- Results live in the server process's memory, so each worker process (and
  each browser tab of a `hstream build` site) has its own cache.

## Navigation

### `hs.nav(items, default_value=None)`

A navigation bar (`<nav>`) rendered where it is called. Returns the selected
item. Items are strings, or functions that render custom nav content:

```python
def brand():
    hs.markdown("**MyApp**")


page = hs.nav([brand, "Home", "About"], default_value="Home", key="page")
if page == "About":
    hs.markdown("About us")
```

The selected item gets `aria-current="page"`.

### `hs.nav_bar`

A `<nav>` bar at the current position, whose contents sit on one row:

```python
with hs.nav_bar:
    hs.markdown("**MyApp**")
    page = hs.nav(["Home", "About"], key="page")
```

Use it on a placeholder to put the bar there, for content only known later in
the script:

```python
header = hs.placeholder()
...
with header.nav_bar:
    hs.markdown(f"{count} items")
```

## Custom components

```python
from hstream import component, hs


@component
def badge(self, label, key=None, **kwargs):
    with self.tag("span", ("class", "badge")):
        self.text(f"{label}: {kwargs['value']}")
    # Optional: format the stored value before it is returned to the script.
    return lambda value: value or "none"


result = hs.badge("Status")
```

The decorated function receives `key` and `kwargs["value"]` (the session value
for that key). To make it interactive, give an element
`hx-post="/set_component_value?component_id={key}"` and either a
`name="new_value"` input or `&new_value=...` in the URL. Custom components also
work on placeholders (`p.badge(...)`).

Inside a component, `self.attr(...)` sets attributes on the element being
rendered, and `hs.page_asset(html)` adds a `<link>`, `<script>` or `<style>`
to the page once (deduplicated by its exact text, rendered in `#hs-app` right
after `<main>`), so CSS/JS a component needs only loads on pages that use it.

`@component(tag="my-switch")` makes the component's container that element
instead of a `<div>`: the component is then a single element, so it can be a
direct child where CSS or slots need one (a custom element inside a group, a
`slot="footer"` child). Set its attributes with `self.attr(...)`:

```python
@component(tag="sl-switch")
def switch(self, label, key=None, **kwargs):
    url = f"/set_component_value?component_id={key}&new_value=false"
    self.attr(("hx-post", url), ("name", "new_value"), ("value", "true"))
    self.attr(("checked", "" if kwargs["value"] == "true" else None))
    self.text(label)
    return lambda value: value == "true"
```

`@component(name="other_name")` registers it under another name.

## Components from other packages (plugins)

A package adds components to HStream in two steps.

**1. Register a namespace when the package is imported.** Its methods are
components, written like `@component` ones:

```python
# my_widgets/__init__.py
from hstream import ComponentNamespace, component_wrapper, register_namespace


class Widgets(ComponentNamespace):
    @component_wrapper
    def stars(self, label, default_value=3, key=None, **kwargs):
        url = f"/set_component_value?component_id={key}"
        with self.tag("label"):
            self.text(label)
            self.stag(
                "input",
                ("type", "range"),
                ("min", 1),
                ("max", 5),
                ("name", "new_value"),
                ("hx-post", url),
                ("value", kwargs["value"]),
            )
        return int


register_namespace("widgets", Widgets())
```

**2. Declare an entry point** so HStream finds it without an import:

```toml
# my_widgets' pyproject.toml
[project.entry-points."hstream.components"]
widgets = "my_widgets"
```

Scripts then use `from hstream import widgets` (`widgets.stars("Rate")`),
or `hs.widgets.stars(...)`, or `p.widgets.stars(...)` on a placeholder.

- Entry points are imported once, the first time a script asks `hs` for a
  name it doesn't define or imports one from `hstream`. A plugin that fails
  to import is logged, not raised. `HSTREAM_DISABLE_PLUGINS=1` skips them all.
- A single top-level component needs no namespace: `@component` at import
  time makes it `hs.<name>`.
- `@component_wrapper(tag="x-y")` makes the component that element instead
  of a wrapping `<div>`, and `self.page_asset(html)` loads CSS/JS once per
  page (see Custom components).
- `hstream build` bundles installed plugins into the browser build.

[`hstream-webawesome`](../../hstream-webawesome/README.md)
(`pip install "hstream[webawesome]"`) is a full example: every
[Web Awesome](https://webawesome.com) component as `from hstream import wa`.
[`hstream-3d`](../../hstream-3d/README.md) (`pip install "hstream[3d]"`) adds
3D viewers that return where the user clicked (`viewer3d.model_viewer`,
`viewer3d.babylon`).
[`hstream-outline`](../../hstream-outline/README.md)
(`pip install "hstream[outline]"`) adds `hs.outline(default_value=None)`, a
Workflowy-style outliner that returns its tree as a list of
`{"id", "title", "text", "collapsed", "children"}` dicts.
