"""Components shipped by other packages.

A package adds components to ``hs`` in one of two ways, both run when the
package is imported:

* ``@hstream.component`` on a function makes it ``hs.<name>``.
* ``hstream.register_namespace("wa", WebAwesome())`` makes a whole set of
  components available as ``hs.wa.<name>``. The object is an instance of a
  :class:`ComponentNamespace` subclass whose methods are components
  (``@component_wrapper``) or plain rendering helpers.

To be found without an import in the user's script, the package declares an
entry point in the ``hstream.components`` group::

    [project.entry-points."hstream.components"]
    webawesome = "hstream_webawesome"

HStream imports every such entry point the first time a script asks ``hs`` for
a name it doesn't have (``hs.wa``) or imports one from ``hstream`` (``from
hstream import wa``), so plugins cost nothing until used. If the
entry point is a callable it is also called, as an explicit ``register()``
hook. Set ``HSTREAM_DISABLE_PLUGINS=1`` to skip them.
"""

import logging
import os
from typing import Dict

from hstream.components.components import ComponentsGeneric

ENTRY_POINT_GROUP = "hstream.components"

_namespaces: Dict[str, "ComponentNamespace"] = {}
_plugins_loaded = False


class ComponentNamespace(ComponentsGeneric):
    """Base class for a group of plugin components (``hs.<namespace>.<name>``).

    It has the same builder API as ``hs`` (``self.tag``, ``self.text``,
    ``self.attr``, ``self.page_asset``, ``self.component_value``), so methods
    decorated with ``@component_wrapper`` work exactly as built-ins do.
    """


def register_namespace(name: str, namespace: ComponentNamespace) -> ComponentNamespace:
    """Make ``namespace`` available as ``hs.<name>``, replacing any of that name."""
    if isinstance(namespace, type):
        namespace = namespace()
    if not isinstance(namespace, ComponentsGeneric):
        raise TypeError(
            f"hs.{name} must be a ComponentNamespace instance, got {namespace!r}"
        )
    _namespaces[name] = namespace
    return namespace


def get_namespace(name: str):
    return _namespaces.get(name)


def find_namespace(name: str):
    """The namespace registered as ``name``, importing plugins on first miss."""
    namespace = _namespaces.get(name)
    if namespace is None and not _plugins_loaded:
        load_plugins()
        namespace = _namespaces.get(name)
    return namespace


def load_plugins() -> None:
    """Import every installed package registered under ``hstream.components``.

    Runs once; later calls are no-ops. A plugin that fails to load is logged
    and skipped, so one broken package can't break every app.
    """
    global _plugins_loaded
    if _plugins_loaded or os.environ.get("HSTREAM_DISABLE_PLUGINS"):
        return
    # Set first: a plugin that looks names up on ``hs`` must not recurse.
    _plugins_loaded = True

    from importlib.metadata import entry_points

    for ep in entry_points(group=ENTRY_POINT_GROUP):
        try:
            obj = ep.load()  # importing runs @component / register_namespace
            if callable(obj) and not isinstance(obj, type):
                obj()
        except Exception:
            logging.getLogger("hstream").exception(
                "hstream plugin %r failed to load", ep.name
            )
