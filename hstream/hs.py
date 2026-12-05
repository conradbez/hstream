from hstream.components.components import Components
from hstream.components.styling_components import StyledComponents
from hstream.context import current_tree
from hstream.state import Cache, State
from hstream.tree import SlotHandle, TagContext


class hs(Components, StyledComponents):
    """The ``hs`` facade users import.

    It holds no state: every call renders into the render tree of the request
    that is currently running the script (see ``hstream.context``).
    """

    #: ``@hs.cache``: memoize slow functions across reruns (see ``hstream.state``).
    cache = Cache()
    #: ``hs.state``: a per-session dict that survives reruns.
    state = State()

    def placeholder(self) -> SlotHandle:
        """Reserve a spot in the page to fill (and overwrite) later.

        Example::

            status = hs.placeholder()
            hs.markdown("Below the status line")
            status.markdown("Done!")       # renders above "Below the status line"
            with status:                   # replaces the content with several items
                hs.markdown("Step 2")
                hs.button("Again")
        """
        tree = current_tree()
        return SlotHandle(tree, tree.placeholder(), self)

    def __getattr__(self, name: str):
        """Names ``hs`` doesn't define: plugin namespaces and components.

        Only reached when normal lookup fails, so built-ins are never
        shadowed. The first miss imports installed plugins (see
        ``hstream.plugins``), then looks again.
        """
        if name.startswith("__"):
            raise AttributeError(name)
        from hstream import plugins

        loaded_before = plugins._plugins_loaded
        namespace = plugins.find_namespace(name)
        if namespace is None and not loaded_before and hasattr(type(self), name):
            return getattr(self, name)  # a plugin added an @component
        if namespace is None:
            raise AttributeError(
                f"hs has no component {name!r}. If it comes from a plugin "
                "package, check that the package is installed."
            )
        return namespace

    # Streamlit name for the same thing.
    empty = placeholder

    @property
    def nav_bar(self) -> TagContext:
        """A ``<nav>`` bar at the current position; its contents sit on one row.

        Example::

            with hs.nav_bar:
                hs.markdown("**MyApp**")
                page = hs.nav(["Home", "About"])

            header = hs.placeholder()
            ...
            with header.nav_bar:           # renders where the placeholder is
                hs.markdown(f"{count} items")
        """
        return current_tree().tag("nav", klass="hs-nav-bar")
