import inspect
import types
from functools import wraps
from pathlib import Path
from typing import Any, List, Optional
from urllib.parse import quote

from hstream.context import current_session, current_tree
from hstream.tree import TagContext
from hstream.uploads import is_own_upload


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


def component_wrapper(component_function):
    """Turn a rendering function into an ``hs`` component.

    The wrapper gives the component a key (the explicit ``key=`` or its
    structural path in the render tree), looks its current value up in the
    session, renders it inside ``<div id="container_for_<key>">`` and returns
    the value, formatted by the function the component returns (if any).
    """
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
        container = tree.open_component(get("key"))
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


def component(component_function):
    """Register a function as a component: ``@component`` makes it ``hs.<name>``."""
    wrapped_func = component_wrapper(component_function)
    setattr(Components, component_function.__name__, wrapped_func)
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
        self, label: List[str], default_value: str = None, key: str = None, **kwargs
    ):
        """Dropdown component for user to select from a list of options.

        Args:
            label (List[str]): Options to display to user.
            default_value (str, optional): Value to select when component loads the first time. Defaults to None.
            key (str, optional): Unique key for the component. Defaults to None.

        Returns:
            The selected option (``default_value`` before the user picks one).
        """
        current = kwargs["value"]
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
                        with self.tag("li", ("hx-post", _post_url(key, item))):
                            with self.tag(
                                "a", ("aria-current", "page" if current else None)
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
