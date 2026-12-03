"""Per-request state for a script run.

The ``hs`` object users import is a module-level singleton, but every request
needs its own render tree and its own session. Both live in ``ContextVar``s so
concurrent requests (threads under ``runserver``/Gunicorn) never see each
other's state, and helper modules imported by a user script automatically
write into whichever request is running them.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import TYPE_CHECKING, Iterator, MutableMapping

if TYPE_CHECKING:
    from hstream.tree import RenderTree

_current_tree: ContextVar["RenderTree"] = ContextVar("hs_current_tree")
_current_session: ContextVar[MutableMapping] = ContextVar("hs_current_session")

_NO_RUN_MESSAGE = (
    "No HStream script run is active. `hs` components only work while HStream "
    "is running your script (e.g. `hstream run app.py`), or inside "
    "`hstream.context.run_context(...)` in tests."
)


def current_tree() -> "RenderTree":
    try:
        return _current_tree.get()
    except LookupError:
        raise RuntimeError(_NO_RUN_MESSAGE) from None


def current_session() -> MutableMapping:
    try:
        return _current_session.get()
    except LookupError:
        raise RuntimeError(_NO_RUN_MESSAGE) from None


@contextmanager
def run_context(tree: "RenderTree", session: MutableMapping) -> Iterator["RenderTree"]:
    """Bind ``tree`` and ``session`` for the duration of one script run."""
    tree_token = _current_tree.set(tree)
    session_token = _current_session.set(session)
    try:
        yield tree
    finally:
        _current_session.reset(session_token)
        _current_tree.reset(tree_token)
