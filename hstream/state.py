"""``hs.cache`` and ``hs.state``: values that outlive one script run.

Every interaction reruns the whole script, so anything slow (loading a file,
calling an API, training a model) runs again each time, and plain variables
start over. These two fix that:

- ``hs.cache`` memoizes a function in the server process, shared by every
  session: the same arguments return the stored result without calling it.
- ``hs.state`` is a per-page dict kept in the state token next to component
  values, so it travels with the page like its inputs do.
"""

import hashlib
import inspect
import json
import marshal
import pickle
import threading
import time
from collections import OrderedDict
from functools import wraps
from typing import Any, Callable, Dict, Iterator, MutableMapping, Optional

from hstream.context import current_session

# function id -> OrderedDict(args key -> (stored at, value)), oldest first.
_store: Dict[str, "OrderedDict[str, tuple]"] = {}
_lock = threading.Lock()


def _function_id(fn: Callable) -> str:
    """Stable across reruns (the script defines a new function object each
    time) and changes when the function's source does."""
    try:
        body = inspect.getsource(fn).encode()
    except (OSError, TypeError):
        body = marshal.dumps(fn.__code__)
    digest = hashlib.sha256(body).hexdigest()[:16]
    return f"{fn.__module__}.{fn.__qualname__}:{digest}"


def _args_key(args: tuple, kwargs: dict) -> str:
    call = (args, sorted(kwargs.items()))
    try:
        data = pickle.dumps(call, protocol=4)
    except Exception:
        data = repr(call).encode()
    return hashlib.sha256(data).hexdigest()


class Cache:
    """``hs.cache``: memoize a function across reruns and sessions.

    ::

        @hs.cache
        def load(path):
            return pd.read_csv(path)

        @hs.cache(ttl=600, max_entries=32)
        def fetch(city):
            return requests.get(URL, params={"q": city}).json()

    Results are keyed by the function's source and its arguments (pickled, or
    their ``repr`` if they don't pickle), held in this process's memory, and
    shared by every session: don't mutate a returned value. Globals the
    function reads are not part of the key; pass them as arguments. Calls
    that raise are not cached. ``ttl`` is in seconds; ``max_entries`` drops
    the least recently used results. ``hs.cache.clear()`` empties every cache,
    ``fn.clear()`` one function's.
    """

    def __call__(
        self,
        fn: Optional[Callable] = None,
        *,
        ttl: Optional[float] = None,
        max_entries: Optional[int] = None,
    ):
        if fn is None:
            return lambda f: self(f, ttl=ttl, max_entries=max_entries)
        fid = _function_id(fn)

        @wraps(fn)
        def cached(*args, **kwargs):
            key = _args_key(args, kwargs)
            now = time.monotonic()
            with _lock:
                entries = _store.setdefault(fid, OrderedDict())
                hit = entries.get(key)
                if hit is not None and (ttl is None or now - hit[0] < ttl):
                    entries.move_to_end(key)
                    return hit[1]
            # Computed outside the lock: two sessions asking at once may both
            # compute, which is cheaper than serialising every cached call.
            value = fn(*args, **kwargs)
            with _lock:
                entries = _store.setdefault(fid, OrderedDict())
                entries[key] = (time.monotonic(), value)
                entries.move_to_end(key)
                while max_entries is not None and len(entries) > max_entries:
                    entries.popitem(last=False)
            return value

        def clear() -> None:
            with _lock:
                _store.pop(fid, None)

        cached.clear = clear
        return cached

    def clear(self) -> None:
        """Forget every cached result."""
        with _lock:
            _store.clear()


_PREFIX = "hs_state:"


class State(MutableMapping):
    """``hs.state``: a dict that keeps its values between runs of one session.

    ::

        hs.state.setdefault("count", 0)
        if hs.button("Add one"):
            hs.state["count"] += 1
        hs.markdown(f"Clicked {hs.state['count']} times")

    Attribute access works too (``hs.state.count``). Values live in the
    page's signed state token beside component values, so they must be
    JSON-serialisable (strings, numbers, booleans, None, lists and dicts of
    those), are sent with every request, and start over on a fresh visit
    (``GET /``), like inputs. Store data that is large or slow to build with
    ``hs.cache`` instead, keyed by something small kept here.
    """

    def _session(self) -> MutableMapping:
        return current_session()

    def __getitem__(self, name: str) -> Any:
        try:
            return self._session()[_PREFIX + name]
        except KeyError:
            raise KeyError(name) from None

    def __setitem__(self, name: str, value: Any) -> None:
        try:
            json.dumps(value)
        except (TypeError, ValueError) as error:
            raise TypeError(
                f"hs.state[{name!r}] must be JSON-serialisable (it is stored "
                f"in the session): {error}. Keep large or complex objects in "
                "an @hs.cache function instead."
            ) from None
        self._session()[_PREFIX + name] = value

    def __delitem__(self, name: str) -> None:
        try:
            del self._session()[_PREFIX + name]
        except KeyError:
            raise KeyError(name) from None

    def __iter__(self) -> Iterator[str]:
        keys = [k for k in self._session().keys() if k.startswith(_PREFIX)]
        return iter(k[len(_PREFIX) :] for k in keys)

    def __len__(self) -> int:
        return sum(1 for _ in self)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self[name]
        except KeyError:
            raise AttributeError(f"hs.state has no {name!r}") from None

    def __setattr__(self, name: str, value: Any) -> None:
        self[name] = value

    def __delattr__(self, name: str) -> None:
        try:
            del self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __repr__(self) -> str:
        return f"hs.state({dict(self.items())!r})"
