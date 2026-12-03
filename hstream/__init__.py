from hstream.components.components import component as component
from hstream.components.components import component_wrapper as component_wrapper
from hstream.hs import hs as _HS
from hstream.plugins import ComponentNamespace as ComponentNamespace
from hstream.plugins import register_namespace as register_namespace

hs = _HS()

__all__ = [
    "hs",
    "component",
    "component_wrapper",
    "ComponentNamespace",
    "register_namespace",
]


def __getattr__(name: str):
    """``from hstream import wa``: plugin namespaces importable by name.

    The same object as ``hs.wa``. Submodule names (``hstream.uploads``) are
    left to the import system, so importing those never loads plugins.
    """
    from importlib.util import find_spec

    if name.startswith("__") or find_spec(f"{__name__}.{name}") is not None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from hstream import plugins

    namespace = plugins.find_namespace(name)
    if namespace is None:
        raise AttributeError(
            f"module {__name__!r} has no attribute {name!r}. If it is a "
            "component package's namespace, check that the package is installed."
        )
    return namespace
