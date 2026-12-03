import inspect
import types
from functools import wraps
from pathlib import Path
from typing import Any, List, Optional
from urllib.parse import quote

from hstream.context import current_session, current_tree
from hstream.tree import TagContext
from hstream.uploads import is_own_upload

SCREENSHOT_JS = "https://cdn.jsdelivr.net/npm/modern-screenshot@4.7.0/dist/index.js"

# Draws the screenshot's target, then posts the PNG through the component's
# hidden file input, exactly as if the user had uploaded it.
_SCREENSHOT_SCRIPT = """
window.hsScreenshot = window.hsScreenshot || function (button) {
  var box = button.closest('[data-hs-screenshot]');
  var input = box.querySelector('input[type=file]');
  var target = document.querySelector(box.dataset.hsScreenshot);
  if (!target) { console.error('hs.screenshot: no element matches', box.dataset.hsScreenshot); return; }
  button.setAttribute('aria-busy', 'true');
  // A WebGL canvas reads back blank unless it kept its drawing buffer, so
  // 3D viewers render a still of themselves, and the pins (their children,
  // drawn over the canvas) are painted on top where they are on screen.
  var VIEWERS = 'model-viewer, babylon-viewer';
  var scale = window.devicePixelRatio || 1;
  function render(viewer) {
    try {
      if (viewer.toDataURL) return viewer.toDataURL('image/png');  // model-viewer
      var scene = viewer.viewerDetails && viewer.viewerDetails.scene;  // babylon
      if (scene) { scene.render(); return scene.getEngine().getRenderingCanvas().toDataURL('image/png'); }
    } catch (e) {}
    return null;
  }
  function load(src) {
    return new Promise(function (resolve, reject) {
      var img = new Image(); img.onload = function () { resolve(img); }; img.onerror = reject; img.src = src;
    });
  }
  async function still(viewer) {
    var src = render(viewer);
    if (!src) return null;
    var box = viewer.getBoundingClientRect();
    var canvas = document.createElement('canvas');
    canvas.width = box.width * scale; canvas.height = box.height * scale;
    var ctx = canvas.getContext('2d');
    ctx.drawImage(await load(src), 0, 0, canvas.width, canvas.height);
    for (var pin of viewer.children) {
      var shown = pin.getBoundingClientRect().width ? pin : pin.firstElementChild;
      if (!shown) continue;
      var r = shown.getBoundingClientRect();
      if (!r.width || getComputedStyle(shown).visibility === 'hidden') continue;
      // The pin, then any part of it laid out outside its box (a label
      // beside a dot), each drawn where it is on screen.
      var parts = [shown].concat(Array.from(shown.querySelectorAll('*')).filter(function (el) {
        var c = el.getBoundingClientRect();
        return c.width && (c.left < r.left || c.right > r.right || c.top < r.top || c.bottom > r.bottom);
      }));
      for (var part of parts) {
        var at = part.getBoundingClientRect();
        try {
          var drawn = await modernScreenshot.domToCanvas(part, {
            scale: scale, width: at.width, height: at.height,
            style: {position: 'static', transform: 'none', margin: '0', left: 'auto', top: 'auto'},
            filter: part === shown ? function (el) { return parts.indexOf(el) < 1; } : null
          });
          ctx.drawImage(drawn, (at.left - box.left) * scale, (at.top - box.top) * scale);
        } catch (e) {}
      }
    }
    return canvas.toDataURL('image/png');
  }
  var originals = Array.from(target.matches(VIEWERS) ? [target] : target.querySelectorAll(VIEWERS));
  var background = getComputedStyle(document.body).backgroundColor;
  // Screenshot components are left out, so don't leave their space blank.
  var skipped = 0;
  target.querySelectorAll('[data-hs-screenshot]').forEach(function (el) {
    var style = getComputedStyle(el);
    skipped += el.getBoundingClientRect().height + parseFloat(style.marginTop) + parseFloat(style.marginBottom);
  });
  Promise.all(originals.map(still)).then(function (stills) { return modernScreenshot.domToBlob(target, {
    height: Math.max(1, target.getBoundingClientRect().height - skipped),
    scale: scale,
    backgroundColor: background,
    filter: function (node) { return !(node.dataset && node.dataset.hsScreenshot !== undefined); },
    onCloneNode: function (root) {
      var clones = root.matches && root.matches(VIEWERS) ? [root] : Array.from(root.querySelectorAll(VIEWERS));
      clones.forEach(function (clone, i) {
        if (!stills[i]) return;
        var rect = originals[i].getBoundingClientRect();
        var img = document.createElement('img');
        img.src = stills[i];
        img.style.cssText = 'display:block;width:' + rect.width + 'px;height:' + rect.height + 'px';
        if (clone === root) { clone.replaceChildren(img); } else { clone.replaceWith(img); }
      });
    }
  }); }).then(function (blob) {
    var files = new DataTransfer();
    files.items.add(new File([blob], input.dataset.filename, {type: 'image/png'}));
    input.files = files.files;
    input.dispatchEvent(new Event('hs-screenshot'));
  }).catch(function (error) {
    console.error('hs.screenshot failed', error);
  }).finally(function () { button.removeAttribute('aria-busy'); });
};
"""


def _post_url(key: str, new_value: Any = None) -> str:
    url = f"/set_component_value?component_id={quote(str(key))}"
    if new_value is not None:
        url += f"&new_value={quote(str(new_value))}"
    return url


def _to_number(value, default):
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


def component_wrapper(component_function=None, *, tag: str = "div"):
    """Turn a rendering function into an ``hs`` component.

    The wrapper gives the component a key (the explicit ``key=`` or its
    structural path in the render tree), looks its current value up in the
    session, renders it inside ``<div id="container_for_<key>">`` and returns
    the value, formatted by the function the component returns (if any).

    ``tag`` changes the container element. A component that is a single
    element (a custom element such as ``<wa-button>``) passes its own tag, so
    it is not wrapped in a ``<div>`` (which would break CSS and slot rules
    that expect it as a direct child), and sets its attributes on the
    container with ``self.attr(...)``::

        @component_wrapper(tag="my-switch")
        def my_switch(self, label, key=None, **kwargs):
            self.attr(("hx-post", f"/set_component_value?component_id={key}"))
            self.text(label)
    """
    if component_function is None:
        return lambda fn: component_wrapper(fn, tag=tag)
    signature = inspect.signature(component_function)
    params = signature.parameters
    var_kw = next(
        (n for n, p in params.items() if p.kind is inspect.Parameter.VAR_KEYWORD),
        None,
    )

    @wraps(component_function)
    def wrapped_component_function(self, *args, **kwargs):
        bound = signature.bind(self, *args, **kwargs)
        bound.apply_defaults()
        arguments = bound.arguments
        extra = arguments.setdefault(var_kw, {}) if var_kw else {}

        def get(name):
            return arguments.get(name) if name in params else extra.get(name)

        tree = current_tree()
        container = tree.open_component(get("key"), tag=tag)
        if "key" in params:
            arguments["key"] = container.key
        elif var_kw:
            extra["key"] = container.key

        value = self.component_value(
            default_value=get("default_value"), key=container.key
        )
        if var_kw:
            extra["value"] = value

        with TagContext(tree, container):
            format_value = component_function(*bound.args, **bound.kwargs)

        return format_value(value) if callable(format_value) else value

    return wrapped_component_function


def component(component_function=None, *, name: str = None, tag: str = "div"):
    """Register a function as a component: ``@component`` makes it ``hs.<name>``.

    ``name`` registers it under another name; ``tag`` is the container
    element (see :func:`component_wrapper`). Packages can ship components
    this way: see ``hstream.plugins``.
    """
    if component_function is None:
        return lambda fn: component(fn, name=name, tag=tag)
    wrapped_func = component_wrapper(component_function, tag=tag)
    setattr(Components, name or component_function.__name__, wrapped_func)
    return wrapped_func


class ComponentsGeneric:
    """The yattag-style builder API components (and users) render with.

    ``self.tag``, ``self.text`` and ``self.doc.asis`` keep working exactly as
    they did when ``hs`` wrapped a ``yattag.Doc``, but write into the current
    request's render tree.
    """

    @property
    def doc(self) -> "DocProxy":
        return DocProxy()

    def tag(self, *args, **kwargs) -> TagContext:
        return current_tree().tag(*args, **kwargs)

    def stag(self, *args, **kwargs) -> None:
        current_tree().stag(*args, **kwargs)

    def text(self, *strings) -> None:
        current_tree().text(*strings)

    def asis(self, *strings) -> None:
        current_tree().asis(*strings)

    def attr(self, *args, **kwargs) -> None:
        """Set attributes on the element being rendered (the open tag)."""
        current_tree().attr(*args, **kwargs)

    def page_asset(self, html: str) -> None:
        """Add ``html`` (a ``<link>``, ``<script>`` or ``<style>``) to the page once.

        Assets render in ``#hs-app`` right after ``<main>``, on the first page
        load and after every interaction, deduplicated by their exact text
        (htmx's morph keeps identical nodes, so they load once). A component calls this for the CSS/JS it needs, so a page only
        loads it when the component is used.
        """
        current_tree().add_asset(html)

    def component_value(self, default_value=None, key=None, **kwargs):
        """The value the user last sent for ``key``, else ``default_value``."""
        return current_session().get(key, default_value)


class DocProxy:
    """``hs.doc``: the subset of ``yattag.Doc`` HStream components use."""

    def tag(self, *args, **kwargs) -> TagContext:
        return current_tree().tag(*args, **kwargs)

    def stag(self, *args, **kwargs) -> None:
        current_tree().stag(*args, **kwargs)

    def text(self, *strings) -> None:
        current_tree().text(*strings)

    def asis(self, *strings) -> None:
        current_tree().asis(*strings)

    def line(self, *args, **kwargs) -> None:
        current_tree().line(*args, **kwargs)

    def attr(self, *args, **kwargs) -> None:
        current_tree().attr(*args, **kwargs)

    def input(self, *args, **kwargs) -> None:
        current_tree().stag("input", *args, **kwargs)

    def select(self, *args, **kwargs) -> TagContext:
        return current_tree().tag("select", *args, **kwargs)

    def getvalue(self) -> str:
        return current_tree().render()


class Components(ComponentsGeneric):
    def html(self, *args, **kwargs) -> TagContext:
        """Raw HTML tag as a context manager: ``with hs.html("section"): ...``."""
        return self.tag(*args, **kwargs)

    def grid(self, *args, **kwargs) -> TagContext:
        """Pico CSS grid: children are laid out in equal columns."""
        return self.tag("div", ("class", "grid"), *args, **kwargs)

    @component_wrapper
    def markdown(self, text: str, key: str = None, **kwargs) -> None:
        import markdown

        self.asis(markdown.markdown(str(text)))

    @component_wrapper
    def text_input(
        self,
        label: str,
        default_value: str = "",
        key: str = None,
        placeholder: str = None,
        **kwargs,
    ) -> str:
        """Displays text input for user to input text.

        Args:
            label (str): Label to display to user describing the text input.
            default_value (str, optional): Value initially entered into text box. Defaults to "".
            key (str, optional): Unique key for the component. Defaults to None.
            placeholder (str, optional): Placeholder text for the input box. Defaults to None.

        Returns:
            str: Text inputted by user.
        """
        value = "" if kwargs["value"] is None else str(kwargs["value"])
        # The input sits inside its label (Pico's pattern), which links them.
        with self.tag("label"):
            self.text(label)
            self.stag(
                "input",
                ("name", "new_value"),
                ("hx-post", _post_url(key)),
                ("type", "text"),
                ("value", value),
                ("placeholder", placeholder or None),
            )
        return lambda x: "" if x is None else str(x)

    @component_wrapper
    def number_input(
        self, label: str, default_value: int = 0, key: str = None, **kwargs
    ):
        """Displays number input for user to input a number.

        Args:
            label (str): Label to display to user describing the number input.
            default_value (int, optional): Value initially entered into number box. Defaults to 0.
            key (str, optional): Unique key for the component. Defaults to None.

        Returns:
            int | float: Number inputted by user (``default_value`` if empty).
        """
        value = _to_number(kwargs["value"], default_value)
        with self.tag("label"):
            self.text(label)
            self.stag(
                "input",
                ("name", "new_value"),
                ("hx-post", _post_url(key)),
                ("type", "number"),
                ("value", "" if value is None else str(value)),
            )
        return lambda x: _to_number(x, default_value)

    @component_wrapper
    def select_box(
        self,
        label: List[str],
        default_value: str = None,
        key: str = None,
        title: str = None,
        **kwargs,
    ):
        """Dropdown component for user to select from a list of options.

        Args:
            label (List[str]): Options to display to user.
            default_value (str, optional): Value to select when component loads the first time. Defaults to None.
            key (str, optional): Unique key for the component. Defaults to None.
            title (str, optional): Text of the ``<label>`` around the dropdown. Defaults to None (no label).

        Returns:
            The selected option (``default_value`` before the user picks one).
        """
        current = kwargs["value"]

        def render_select():
            with self.tag(
                "select",
                ("name", "new_value"),
                ("hx-post", _post_url(key)),
            ):
                for option in label:
                    selected = current is not None and str(current) == str(option)
                    with self.tag(
                        "option",
                        ("value", str(option)),
                        ("selected", "" if selected else None),
                    ):
                        self.text(str(option))

        if title is None:
            render_select()
        else:
            with self.tag("label"):
                self.text(title)
                render_select()

        def to_option(x):
            return next((o for o in label if str(o) == str(x)), x)

        return to_option

    @component_wrapper
    def multiselect(
        self,
        label: List[str],
        default_value: Optional[List[str]] = None,
        key: str = None,
        **kwargs,
    ) -> List[str]:
        """Dropdown of checkboxes; returns the list of checked options."""

        def to_list(x):
            if isinstance(x, (list, tuple)):
                return list(x)
            return [] if x in (None, "") else [x]

        selected = to_list(kwargs["value"])
        with self.tag("form", ("id", key), ("hx-post", _post_url(key))):
            # Tells the server to store the checked values as a list, so
            # unchecking everything is stored as [] rather than "no value".
            self.stag(
                "input", ("type", "hidden"), ("name", "hs_multiple"), ("value", "1")
            )
            with self.tag("details", ("class", "dropdown hs-multiselect")):
                with self.tag("summary"):
                    with self.tag("span", ("class", "hs-chips")):
                        if not selected:
                            with self.tag("span", ("class", "hs-placeholder")):
                                self.text("Select...")
                        for v in selected:
                            with self.tag("span", ("class", "hs-chip")):
                                self.text(str(v))
                with self.tag("ul"):
                    for option in label:
                        with self.tag("li"):
                            with self.tag("label"):
                                self.stag(
                                    "input",
                                    ("name", "new_value"),
                                    ("type", "checkbox"),
                                    ("value", str(option)),
                                    ("checked", "" if option in selected else None),
                                )
                                self.text(str(option))
                    with self.tag("li", ("class", "hs-multiselect-actions")):
                        with self.tag("button", ("type", "submit")):
                            self.text("Apply")
        return to_list

    @component_wrapper
    def slider(
        self,
        label: str,
        minValue: int,
        maxValue: int,
        default_value: int = None,
        key: str = None,
        **kwargs,
    ):
        """Displays a slider for user to input a value within a range.

        Args:
            label (str): Label to display to user describing the slider.
            minValue (int): Minimum value of the slider.
            maxValue (int): Maximum value of the slider.
            default_value (int, optional): Value initially set on the slider. Defaults to ``minValue``.
            key (str, optional): Unique key for the component. Defaults to None.

        Returns:
            int | float: Value selected by user.
        """
        fallback = minValue if default_value is None else default_value
        value = _to_number(kwargs["value"], fallback)
        with self.tag("label", ("for", key)):
            self.text(label)
        self.stag(
            "input",
            ("name", "new_value"),
            ("id", key),
            ("type", "range"),
            ("value", str(value)),
            ("min", minValue),
            ("max", maxValue),
            ("hx-post", _post_url(key)),
        )
        return lambda x: _to_number(x, fallback)

    @component_wrapper
    def nav(self, label: List[str], key: str = None, default_value=None, **kwargs):
        """Navigation bar (a ``<nav>``) rendered where it is called.

        Args:
            label (list): Item names (strings), or functions that render
                custom nav content with other ``hs`` calls.
            key (str, optional): Unique key for the component.
            default_value (str, optional): Item selected before any click.

        Returns:
            str: The selected item.
        """
        with self.tag("nav"):
            with self.tag("ul"):
                for item in label:
                    if isinstance(item, types.FunctionType):
                        item()
                    elif isinstance(item, str):
                        current = kwargs["value"] == item
                        with self.tag("li"):
                            # href makes the link focusable and Enter-activated;
                            # htmx handles the click instead of following it.
                            with self.tag(
                                "a",
                                ("href", "#"),
                                ("hx-post", _post_url(key, item)),
                                ("aria-current", "page" if current else None),
                            ):
                                self.text(item)

    @component_wrapper
    def pyplot(self, fig, height="200px", key: str = None, **kwargs) -> None:
        """Displays a matplotlib plot to the user.

        Args:
            fig (matplotlib.figure.Figure): Matplotlib figure to display.
            height (str, optional): Height of the plot. Defaults to "200px".
            key (str, optional): Unique key for the component. Defaults to None.

        Example::
            import matplotlib.pyplot as plt
            import numpy as np
            x = np.arange(0,4*np.pi,0.1)   # start,stop,step
            y = np.sin(x) * float(sine_height)
            fig, ax = plt.subplots()
            ax.plot(x,y)
            hs.pyplot(fig, key='myplot')
        """
        import io
        from base64 import b64encode

        buffer = io.BytesIO()
        fig.savefig(buffer, format="png")
        base64_data = b64encode(buffer.getvalue()).decode("utf-8")
        self.stag(
            "img",
            ("src", f"data:image/png;base64,{base64_data}"),
            ("alt", "Graph"),
            # Fixed height so swapping images doesn't make the page jump.
            ("height", height),
        )

    @component_wrapper
    def checkbox(
        self,
        label: str,
        default_value: bool = False,
        key: str = None,
        **kwargs,
    ) -> bool:
        """Displays a checkbox for user to input a boolean value.

        Args:
            label (str): Label to display to user describing the checkbox.
            default_value (bool, optional): Value initially set on the checkbox. Defaults to False.
            key (str, optional): Unique key for the component. Defaults to None.

        Returns:
            bool: Whether the box is checked.
        """

        def to_bool(x):
            return str(x).lower() == "true"

        value = to_bool(kwargs["value"])
        with self.tag("label", ("for", key)):
            # An unchecked box submits nothing, so the URL carries the value a
            # click switches to. That also tells an HTTP client what it does.
            self.stag(
                "input",
                ("id", key),
                ("type", "checkbox"),
                ("checked", "" if value else None),
                ("hx-post", _post_url(key, "false" if value else "true")),
            )
            self.text(label)
        return to_bool

    @component_wrapper
    def button(
        self,
        label: str,
        default_value: bool = False,
        key: str = None,
        full_width: bool = False,
        **kwargs,
    ) -> bool:
        """Displays a button for user to click.

        Args:
            label (str): Label to display on the button.
            default_value (bool, optional): Value initially set on the button. Defaults to False.
            key (str, optional): Unique key for the component. Defaults to None.
            full_width (bool, optional): Stretch the button to the full width of its container. Defaults to False.

        Returns:
            bool: True only on the run triggered by clicking it.
        """
        with self.tag(
            "button",
            ("id", key),
            ("type", "button"),
            ("style", "width: 100%" if full_width else None),
            ("hx-post", _post_url(key, "true")),
        ):
            self.text(label)

        # One-shot: a click is True for the run it triggers, then resets.
        session = current_session()
        if session.get(key):
            session[key] = False
        return lambda s: s in ["True", "true", True]

    @component_wrapper
    def write_dataframe(self, df, key: str = None, striped=False, **kwargs) -> None:
        """Writes a dataframe to the web front end.

        Args:
            df (pd.DataFrame): Dataframe to write to the web front end.
            key (str, optional): Unique key for the component. Defaults to None.
            striped (bool, optional): Whether to add striped styling to the table. Defaults to False.
        """
        html = (
            df.to_html(classes="", border="", justify="unset")
            .replace(' style="text-align: unset;"', "")
            .replace(' class="dataframe"', ' class="striped"' if striped else "")
        )
        with self.tag("div", klass="overflow-auto"):
            self.asis(html)

    @component_wrapper
    def file_upload(
        self,
        label: str,
        accept: str = "*",
        key: str = None,
        **kwargs,
    ):
        """Displays file upload input for user to upload files.

        Each session's uploads are saved to their own folder under ``./tmp/``.

        Args:
            label (str): Label to display to user describing the file upload.
            accept (str, optional): File types to accept (e.g., ".3mf,.gcode"). Defaults to "*".
            key (str, optional): Unique key for the component. Defaults to None.

        Returns:
            str: Path of the uploaded file (open it with ``open(path)``), or
            None if no file is uploaded.
        """
        session = current_session()

        def to_path(x):
            return x if is_own_upload(x, session) else None

        path = to_path(kwargs.get("value"))
        with self.tag("label"):
            self.text(label)

        if path:
            with self.tag("p"):
                with self.tag("span"):
                    self.text(f"Current file: {Path(path).name}")
                self.text(" ")
                with self.tag(
                    "button",
                    ("type", "button"),
                    ("class", "secondary"),
                    ("hx-post", _post_url(key, "")),
                ):
                    self.text("Remove")
        else:
            self.stag(
                "input",
                ("name", "new_value"),
                ("type", "file"),
                ("accept", accept),
                ("hx-post", _post_url(key)),
                ("hx-encoding", "multipart/form-data"),
            )

        return to_path

    @component_wrapper
    def screenshot(
        self,
        label: str = "Take screenshot",
        target: str = "#hs-content",
        key: str = None,
        preview: bool = True,
        **kwargs,
    ):
        """A button that saves a PNG of part of the page.

        The browser draws ``target`` (a CSS selector: the whole app by
        default, ``"#container_for_<key>"`` for one component, or any element
        you give an id with ``hs.html("section", id="report")``) and posts it
        like an uploaded file. The screenshot button itself is left out.

        Args:
            label (str): Button text.
            target (str): CSS selector of the element to capture.
            key (str, optional): Unique key for the component.
            preview (bool): Show the latest screenshot under the button.

        Returns:
            str: Path of the latest screenshot (a PNG in this session's
            ``./tmp/`` folder), or None before the first one.

        Drawn by the browser from the page's HTML and CSS (modern-screenshot,
        loaded from a CDN on pages that use this), so it matches what the user
        sees, except content the browser won't let a page read: cross-origin
        images without CORS, and WebGL canvases that don't keep their drawing
        buffer (``<model-viewer>`` and Babylon viewers are handled).
        """
        session = current_session()
        path = kwargs.get("value")
        path = path if is_own_upload(path, session) else None

        self.page_asset(
            f'<script src="{SCREENSHOT_JS}"></script>'
            f"<script>{_SCREENSHOT_SCRIPT}</script>"
        )
        self.attr(("data-hs-screenshot", target))
        with self.tag(
            "button",
            ("type", "button"),
            ("class", "secondary"),
            ("onclick", "hsScreenshot(this)"),
        ):
            self.text(label)
        self.stag(
            "input",
            ("name", "new_value"),
            ("type", "file"),
            ("hidden", ""),
            ("data-filename", f"screenshot-{key}.png"),
            ("hx-post", _post_url(key)),
            ("hx-trigger", "hs-screenshot"),
            ("hx-encoding", "multipart/form-data"),
        )
        if path and preview:
            import base64

            data = base64.b64encode(Path(path).read_bytes()).decode("ascii")
            self.stag(
                "img",
                ("src", f"data:image/png;base64,{data}"),
                ("alt", "Latest screenshot"),
                (
                    "style",
                    "max-width: 100%; border: 1px solid var(--pico-muted-border-color)",
                ),
            )
        return lambda value: value if is_own_upload(value, session) else None
