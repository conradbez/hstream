# Migration Plan (`todo.md`)

Step-by-step plan that moved HStream from the async polling / flat-buffer design to Pure Synchronous HTTP + `RenderTree` + `hs.placeholder()` + fixed `nav`, now described in [`architecture.md`](./architecture.md).

**Status: complete** (branch `feat/sync-render-tree`). Notes below mark where the build differs from the original plan.

Each milestone should leave the repo in a clean, runnable, tested state.

---

## Milestone 0: Test Infrastructure Prep

- [x] Decouple unit tests and Django `Client` HTTP tests from the session-wide live server in `tests/conftest.py` (move the port-9000 `hstream run` subprocess from `pytest_sessionstart` into a scoped fixture used only by E2E / `curl` tests, and remove the blind `sleep(10)` where readiness polling works).
- [x] Add a minimal pytest marker setup in `pyproject.toml` (`unit`, `http`, `e2e`) so fast tests (`pytest -m "not e2e"`) run in under a second locally and in CI.
- [x] Verify existing tests (`tests/1_basic_test.py`, `tests/2_components_test.py`) still run cleanly against the refactored fixture.
  - Moved to `tests/e2e/test_basic.py` and `tests/e2e/test_components.py`. Layers live in `tests/unit`, `tests/http_client`, `tests/live`, `tests/e2e`; markers also include `live`.

---

## Milestone 1: Core `RenderTree`, `Slot`, and `ContextVar` Layer

- [x] Create `hstream/context.py` with `ContextVar`s for `_current_tree` and `_current_session`, plus a `run_context(tree, session)` context manager that guarantees `reset(token)` in `finally`.
- [x] Create `hstream/tree.py` implementing:
  - [x] `HtmlLeaf`, `TagNode`, `Slot` (`mode="append" | "replace"`), and `RenderTree` (`nav` + `main` root slots, `active_stack`, `seen_keys`).
  - [x] Structural path ID generation (`hs_main_0`, `hs_nav_0`, `hs_main_2_0`), with counter reset on `"replace"` overwrites.
  - [x] O(1) duplicate key detection (`seen_keys`) recording clear error messages without BeautifulSoup.
    - `seen_keys` is a `Counter`; clearing a placeholder gives its keys back so overwrites aren't reported as duplicates. The error card is added at render time.
  - [x] `RenderTree.render()` outputting `<nav class="container"><div id="hs-nav">...</div></nav><main class="container" id="hs-content">...</main>`.
  - [x] `SlotHandle` proxy supporting component calls, `with handle:` (clears on entry, appends children inside block), and `handle.clear()`.
- [x] Write unit tests for `tree.py` and `context.py` (see [`test-overview.md`](./test-overview.md) §1).

---

## Milestone 2: Port `hs`, Components, Placeholders, and `nav`

- [x] Update `hstream/hs.py` and `hstream/__init__.py` so `hs` is a stateless facade delegating to `hstream/context.py`:
  - [x] Expose `hs.placeholder()` (and optional alias `hs.empty()` if desired).
  - [x] Expose `hs.nav_bar` (a `SlotHandle` targeting `tree.nav`).
  - [x] Update `hs.html(...)` and `hs.grid(...)` to push/pop `TagNode` onto `RenderTree.active_stack` (preserving `yattag` attribute/text escaping).
- [x] Update `@component_wrapper` and `@component` in `hstream/components/components.py`:
  - [x] Read component values from `_current_session` instead of `_hs_session` in `__builtins__`.
  - [x] Use `RenderTree` structural path IDs instead of `inspect.stack()` (`get_key_based_on_call`).
  - [x] Render each component into a local `yattag.Doc` fragment and attach it to the active `Slot` / `TagNode`.
    - Instead of a separate yattag `Doc`, `self.tag`/`self.text`/`self.doc.asis` write `TagNode`s straight into the tree (same API, yattag's escaping helpers). Components that call other components (nav function items) and placeholders inside components then land in the right place.
  - [x] Ensure `SlotHandle` exposes all `Components`, `StyledComponents`, and dynamically registered `@component` functions.
- [x] Port `hs.nav(...)`:
  - [x] Write directly into `tree.nav` (`#hs-nav`).
  - [x] Remove the inline `hyperscript` string, `style="display:none"`, and `visibility="hidden"` hacks.
- [x] Clean up component htmx attributes for single-root `#hs-app` swapping:
  - [x] Remove `hx-swap="none"` workarounds on `text_input`, `button`, `nav`, and `file_upload` so they inherit `hx-target="#hs-app"` and `hx-swap="innerMorph"` from `#hs-app`.
  - [x] Fix `multiselect` submission handling (currently `xfail` in `tests/2_components_test.py`: checkboxes submit per-option keys rather than `new_value`, so `set_component_value` needs to collect checked values cleanly).
  - [x] Review `number_input` trigger (`focusout` vs `change`/`input`) now that htmx 4 `innerMorph` protects focused inputs.
    - Uses the default `change` trigger, like `text_input`.
- [x] Write unit tests for all components, custom `@component`, and `SlotHandle` interactions.

---

## Milestone 3: Pure Synchronous Django Views & Template Cleanup

- [x] Rewrite `hstream/django_server/hs/views.py`:
  - [x] `execute_user_script(file_path, session) -> str`: compiles and executes the full script (standard `compile` + `exec`, preserving real line numbers/tracebacks) inside `run_context(RenderTree(), session)`. Catches exceptions and appends `error_html.html` to `tree.main`.
  - [x] `index(request)` (`GET /`): resets session for fresh visit, calls `execute_user_script`, and injects the rendered `#hs-app` HTML into `format_html.html`.
  - [x] `set_component_value(request)` (`POST /set_component_value`): parses `new_value` / multi-value checkbox payloads / uploaded files (`request.FILES`, saved cleanly), persists to `request.session`, calls `execute_user_script`, and returns `HttpResponse(app_html)`.
  - [x] Handle one-shot components (like `hs.button`, which resets its session value to `False` after reading `True`) cleanly inside `request.session` and save the session after execution.
- [x] Update `hstream/django_server/hs/urls.py`: keep only `/` and `/set_component_value`.
- [x] Update `hstream/templates/format_html.html` and `hstream/template.py`:
  - [x] Remove `hyperscript.org@0.9.13`.
  - [x] Remove `#run_hs_dummy` and all polling triggers/delays (`50ms`, `200ms`, `300ms`, `update_content_event`, `trigger_run_hs_event`).
  - [x] Place `#spinner` outside `#hs-app`.
  - [x] Configure `#hs-app` with htmx 4 `hx-target:inherited="#hs-app"`, `hx-swap:inherited="innerMorph"`, `hx-indicator:inherited="#spinner"`, and accept pre-rendered `{{ app_html }}` on `GET /`.
  - [x] Update the in-flight input-locking / focus-caret preservation script to trigger on component `POST` requests inside `#hs-app` (instead of `#run_hs_dummy`).
    - Locks only the element whose request is in flight, and `#hs-app` has `hx-sync:inherited="#hs-app:queue all"`. Locking every input would drop the button click when a user types in a box and then clicks a button (the blur posts the box, which would disable the button). Queueing also stops two POSTs from the same session overwriting each other's session writes.
- [x] Delete dead code:
  - [x] Remove `hstream/django_server/hs/session_utils.py`.
  - [x] Remove `pick_a_strategy`, `get_hs_ids_with_content`, `check_duplicate_ids_is_present`, and `split_code_into_blocks` from `hstream/utils.py` (delete `utils.py` if empty, and check if `beautifulsoup4` can also be dropped from `pyproject.toml` runtime dependencies!).
    - `utils.py` deleted; `beautifulsoup4` dropped from runtime dependencies and `uv.lock`.
  - [x] Remove `docs/contribution/update_strategies.md` and empty `tests/test_diff_strategies.py`.

---

## Milestone 4: Full Verification Across All Test Strategies

- [x] Implement the Django HTTP `Client` test suite covering plain-HTML `GET`/`POST`, session state, concurrent users, errors, file upload, and LLM-agent multi-step flows (see [`test-overview.md`](./test-overview.md) §2).
- [x] Implement the `curl` / live-HTTP agent smoke test against a running `hstream run` process (see [`test-overview.md`](./test-overview.md) §3).
- [x] Update and expand Playwright E2E tests (`tests/1_basic_test.py`, `tests/2_components_test.py`, and new placeholder/htmx4 tests):
  - [x] Remove `@pytest.mark.xfail` from `test_nav_is_visible_to_the_user` and verify it passes.
  - [x] Remove `@pytest.mark.xfail` from `test_multiselect_submit_round_trips_selection` and verify it passes.
  - [x] Verify focus/caret preservation, `#spinner` behavior, Enter-key handling, and zero JS console errors.
- [x] Run full pre-commit (`ruff`, `black`) and test suite (`pytest`).

---

## Milestone 5: Docs, Demos & CI Cleanup

- [x] Promote `target-architecture.md` into [`architecture.md`](./architecture.md) (and archive or remove `target-architecture.md` once shipped).
  - `architecture.md` rewritten to describe what was built; `target-architecture.md` removed.
- [x] Add a demo script in `demo/` showcasing `hs.placeholder()`, `hs.nav(...)`, and `with hs.nav_bar:`.
  - `demo/placeholders.py`. `demo/nav_bar.py` now uses `runpy.run_path` (re-importing a module only runs it once per process).
- [x] Update `docs/features/components.md` (currently empty) to document all built-in components including `hs.placeholder()` and `hs.nav_bar`.
- [x] Check `.github/workflows/python-app.yml` so unit + HTTP tests run first as a fast gate, followed by Playwright E2E tests (and re-enable failing CI on test errors once green—note commit `bc4fc5f` temporarily made test failures warnings).
  - Fast gate `pytest -m "not e2e"`, then `pytest -m e2e --reruns 2`; failures fail the job (and so block `publish`).
