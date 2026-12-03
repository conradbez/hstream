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
| `hs.slider(label, minValue, maxValue, default_value=None)` | `int`/`float`; starts at `minValue` when no default is given. |
| `hs.select_box(options, default_value=None)` | The selected option (the original object, not its string). |
| `hs.multiselect(options, default_value=None)` | `list` of checked options; `[]` when none are checked. Selected options show as chips; the "Apply" button submits. |
| `hs.checkbox(label, default_value=False)` | `bool`. |
| `hs.button(label, full_width=False)` | `True` only on the run triggered by the click, `False` otherwise. `full_width=True` stretches it across its container. |
| `hs.file_upload(label, accept="*")` | The uploaded file's path, e.g. `tmp/3f2a…/data.csv` (pass it to `open()` / `pd.read_csv()`), or `None`. Each session's uploads go in their own folder under `./tmp/`, and only that folder's files are returned. Shows a Remove button once a file is uploaded. |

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

`hs.tag`, `hs.text`, `hs.doc.asis` and `hs.doc.attr` give the same yattag-style
API that custom components use.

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
