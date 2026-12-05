"""hs.cache and hs.state (T-STATE-*)."""

import pytest

from hstream import hs
from hstream.state import _function_id


@pytest.fixture(autouse=True)
def empty_cache():
    hs.cache.clear()
    yield
    hs.cache.clear()


def test_cache_returns_stored_result_for_same_args():  # T-STATE-01
    calls = []

    @hs.cache
    def double(x, factor=2):
        calls.append(x)
        return x * factor

    assert double(3) == 6 and double(3) == 6
    assert double(4) == 8 and double(3, factor=3) == 9
    assert calls == [3, 4, 3]


def test_cache_survives_redefinition_like_a_rerun():  # T-STATE-02
    calls = []

    def define():
        @hs.cache
        def load(path):
            calls.append(path)
            return {"rows": 1}

        return load

    first, second = define(), define()  # a new function object each run
    assert first("a.csv") is second("a.csv")
    assert calls == ["a.csv"]


def test_cache_key_changes_with_source():
    def one():
        return 1

    def two():
        return 2

    assert _function_id(one) != _function_id(two)


def test_cache_does_not_store_exceptions():
    calls = []

    @hs.cache
    def flaky():
        calls.append(1)
        if len(calls) == 1:
            raise ValueError("first call fails")
        return "ok"

    with pytest.raises(ValueError):
        flaky()
    assert flaky() == "ok" and flaky() == "ok" and len(calls) == 2


def test_cache_ttl_and_max_entries(monkeypatch):
    import hstream.state as state

    now = [100.0]
    monkeypatch.setattr(state.time, "monotonic", lambda: now[0])
    calls = []

    @hs.cache(ttl=10, max_entries=2)
    def f(x):
        calls.append(x)
        return x

    f(1), f(1)
    now[0] += 11
    f(1)  # expired
    assert calls == [1, 1]
    f(2), f(3)  # 1 is least recently used and dropped
    f(1)
    assert calls == [1, 1, 2, 3, 1]


def test_cache_clear_and_unpicklable_args():
    calls = []

    @hs.cache
    def f(fn):
        calls.append(1)
        return fn(2)

    square = lambda x: x * x  # noqa: E731 (lambdas don't pickle: repr is used)
    assert f(square) == 4 and f(square) == 4 and len(calls) == 1
    f.clear()
    f(square)
    assert len(calls) == 2


def test_state_persists_in_session(run):  # T-STATE-03
    session = {}

    def script():
        hs.state.setdefault("count", 0)
        hs.state["count"] += 1
        return hs.state.count

    assert run(script, session).value == 1
    assert run(script, session).value == 2
    assert session == {"hs_state:count": 2}


def test_state_is_a_dict_apart_from_component_values(run):
    def script():
        hs.text_input("Name", key="name")
        hs.state.items_seen = ["a"]
        hs.state["flag"] = True
        del hs.state["flag"]
        return dict(hs.state), "flag" in hs.state, len(hs.state)

    r = run(script, {"name": "Ada"})
    assert r.value == ({"items_seen": ["a"]}, False, 1)
    assert r.session["name"] == "Ada"


def test_state_rejects_values_the_session_cannot_store(run):
    def script():
        hs.state["obj"] = object()

    with pytest.raises(TypeError, match="JSON-serialisable"):
        run(script)


def test_state_missing_name_errors(run):
    with pytest.raises(AttributeError, match="hs.state has no 'nope'"):
        run(lambda: hs.state.nope)
    assert run(lambda: hs.state.get("nope", 5)).value == 5
