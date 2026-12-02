# Migration Plan (`todo.md`)

Step-by-step plan to move from [`architecture.md`](./architecture.md) to [`target-architecture.md`](./target-architecture.md) (Pure Synchronous HTTP + `RenderTree` + `hs.placeholder()` + fixed `nav`).

Each milestone should leave the repo in a clean, runnable, tested state.

---

## Milestone 0: Test Infrastructure Prep

- [ ] Decouple unit tests and Django `Client` HTTP tests from the session-wide live server in `tests/conftest.py` (move the port-9000 `hstream run` subprocess from `pytest_sessionstart` into a scoped fixture used only by E2E / `curl` tests, and remove the blind `sleep(10)` where readiness polling works).
- [ ] Add a minimal pytest marker setup in `pyproject.toml` (`unit`, `http`, `e2e`) so fast tests (`pytest -m "not e2e"`) run in under a second locally and in CI.
- [ ] Verify existing tests (`tests/1_basic_test.py`, `tests/2_components_test.py`) still run cleanly against the refactored fixture.

---

## Milestone 1: Core `RenderTree`, `Slot`, and `ContextVar` Layer

- [ ] Create `hstream/context.py` with `ContextVar`s for `_current_tree` and `_current_session`, plus a `run_context(tree, session)` context manager that guarantees `reset(token)` in `finally`.
- [ ] Create `hstream/tree.py` implementing:
  - [ ] `HtmlLeaf`, `TagNode`, `Slot` (`mode="append" | "replace"`), and `RenderTree` (`nav` + `main` root slots, `active_stack`, `seen_keys`).
  - [ ] Structural path ID generation (`hs_main_0`, `hs_nav_0`, `hs_main_2_0`), with counter reset on `"replace"` overwrites.
  - [ ] O(1) duplicate key detection (`seen_keys`) recording clear error messages without BeautifulSoup.
  - [ ] `RenderTree.render()` outputting `<nav class="container"><div id="hs-nav">...</div></nav><main class="container" id="hs-content">...</main>`.
  - [ ] `SlotHandle` proxy supporting component calls, `with handle:` (clears on entry, appends children inside block), and `handle.clear()`.
- [ ] Write unit tests for `tree.py` and `context.py` (see [`test-overview.md`](./test-overview.md) §1).

---

## Milestone 2: Port `hs`, Components, Placeholders, and `nav`

- [ ] Update `hstream/hs.py` and `hstream/__init__.py` so `hs` is a stateless facade delegating to `hstream/context.py`:
  - [ ] Expose `hs.placeholder()` (and optional alias `hs.empty()` if desired).
  - [ ] Expose `hs.nav_bar` (a `SlotHandle` targeting `tree.nav`).
  - [ ] Update `hs.html(...)` and `hs.grid(...)` to push/pop `TagNode` onto `RenderTree.active_stack` (preserving `yattag` attribute/text escaping).
- [ ] Update `@component_wrapper` and `@component` in `hstream/components/components.py`:
  - [ ] Read component values from `_current_session` instead of `_hs_session` in `__builtins__`.
  - [ ] Use `RenderTree` structural path IDs instead of `inspect.stack()` (`get_key_based_on_call`).
  - [ ] Render each component into a local `yattag.Doc` fragment and attach it to the active `Slot` / `TagNode`.
  - [ ] Ensure `SlotHandle` exposes all `Components`, `StyledComponents`, and dynamically registered `@component` functions.
- [ ] Port `hs.nav(...)`:
  - [ ] Write directly into `tree.nav` (`#hs-nav`).
  - [ ] Remove the inline `hyperscript` string, `style="display:none"`, and `visibility="hidden"` hacks.
- [ ] Clean up component htmx attributes for single-root `#hs-app` swapping:
  - [ ] Remove `hx-swap="none"` workarounds on `text_input`, `button`, `nav`, and `file_upload` so they inherit `hx-target="#hs-app"` and `hx-swap="innerMorph"` from `#hs-app`.
  - [ ] Fix `multiselect` submission handling (currently `xfail` in `tests/2_components_test.py`: checkboxes submit per-option keys rather than `new_value`, so `set_component_value` needs to collect checked values cleanly).
  - [ ] Review `number_input` trigger (`focusout` vs `change`/`input`) now that htmx 4 `innerMorph` protects focused inputs.
- [ ] Write unit tests for all components, custom `@component`, and `SlotHandle` interactions.

---

## Milestone 3: Pure Synchronous Django Views & Template Cleanup

- [ ] Rewrite `hstream/django_server/hs/views.py`:
  - [ ] `execute_user_script(file_path, session) -> str`: compiles and executes the full script (standard `compile` + `exec`, preserving real line numbers/tracebacks) inside `run_context(RenderTree(), session)`. Catches exceptions and appends `error_html.html` to `tree.main`.
  - [ ] `index(request)` (`GET /`): resets session for fresh visit, calls `execute_user_script`, and injects the rendered `#hs-app` HTML into `format_html.html`.
  - [ ] `set_component_value(request)` (`POST /set_component_value`): parses `new_value` / multi-value checkbox payloads / uploaded files (`request.FILES`, saved cleanly), persists to `request.session`, calls `execute_user_script`, and returns `HttpResponse(app_html)`.
  - [ ] Handle one-shot components (like `hs.button`, which resets its session value to `False` after reading `True`) cleanly inside `request.session` and save the session after execution.
- [ ] Update `hstream/django_server/hs/urls.py`: keep only `/` and `/set_component_value`.
- [ ] Update `hstream/templates/format_html.html` and `hstream/template.py`:
  - [ ] Remove `hyperscript.org@0.9.13`.
  - [ ] Remove `#run_hs_dummy` and all polling triggers/delays (`50ms`, `200ms`, `300ms`, `update_content_event`, `trigger_run_hs_event`).
  - [ ] Place `#spinner` outside `#hs-app`.
  - [ ] Configure `#hs-app` with htmx 4 `hx-target:inherited="#hs-app"`, `hx-swap:inherited="innerMorph"`, `hx-indicator:inherited="#spinner"`, and accept pre-rendered `{{ app_html }}` on `GET /`.
  - [ ] Update the in-flight input-locking / focus-caret preservation script to trigger on component `POST` requests inside `#hs-app` (instead of `#run_hs_dummy`).
- [ ] Delete dead code:
  - [ ] Remove `hstream/django_server/hs/session_utils.py`.
  - [ ] Remove `pick_a_strategy`, `get_hs_ids_with_content`, `check_duplicate_ids_is_present`, and `split_code_into_blocks` from `hstream/utils.py` (delete `utils.py` if empty, and check if `beautifulsoup4` can also be dropped from `pyproject.toml` runtime dependencies!).
  - [ ] Remove `docs/contribution/update_strategies.md` and empty `tests/test_diff_strategies.py`.

---

## Milestone 4: Full Verification Across All Test Strategies

- [ ] Implement the Django HTTP `Client` test suite covering plain-HTML `GET`/`POST`, session state, concurrent users, errors, file upload, and LLM-agent multi-step flows (see [`test-overview.md`](./test-overview.md) §2).
- [ ] Implement the `curl` / live-HTTP agent smoke test against a running `hstream run` process (see [`test-overview.md`](./test-overview.md) §3).
- [ ] Update and expand Playwright E2E tests (`tests/1_basic_test.py`, `tests/2_components_test.py`, and new placeholder/htmx4 tests):
  - [ ] Remove `@pytest.mark.xfail` from `test_nav_is_visible_to_the_user` and verify it passes.
  - [ ] Remove `@pytest.mark.xfail` from `test_multiselect_submit_round_trips_selection` and verify it passes.
  - [ ] Verify focus/caret preservation, `#spinner` behavior, Enter-key handling, and zero JS console errors.
- [ ] Run full pre-commit (`ruff`, `black`) and test suite (`pytest`).

---

## Milestone 5: Docs, Demos & CI Cleanup

- [ ] Promote [`target-architecture.md`](./target-architecture.md) into [`architecture.md`](./architecture.md) (and archive or remove `target-architecture.md` once shipped).
- [ ] Add a demo script in `demo/` showcasing `hs.placeholder()`, `hs.nav(...)`, and `with hs.nav_bar:`.
- [ ] Update `docs/features/components.md` (currently empty) to document all built-in components including `hs.placeholder()` and `hs.nav_bar`.
- [ ] Check `.github/workflows/python-app.yml` so unit + HTTP tests run first as a fast gate, followed by Playwright E2E tests (and re-enable failing CI on test errors once green—note commit `bc4fc5f` temporarily made test failures warnings).
