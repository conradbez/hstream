# Target Architecture (Option 1: Pure Synchronous HTTP + `RenderTree`)

This document defines HStream's target architecture—moving from the current async polling / flat-buffer design ([`architecture.md`](./architecture.md)) to a **pure synchronous HTTP + tree-based slot model** powered by Django and htmx 4 (`innerMorph`).

See [`motivation.md`](./motivation.md) for the guiding principles, [`todo.md`](./todo.md) for the migration plan, and [`test-overview.md`](./test-overview.md) for the verification strategy.

---

## Goals

1. **First-class placeholders & `nav` bar**: Support Streamlit-style `hs.placeholder()` (in-place overwrite, out-of-order fills, `with p:`, `p.clear()`) and a reliable `#hs-nav` region (`hs.nav(...)` and `with hs.nav_bar:`) without `hyperscript` or DOM-teleportation hacks.
2. **Pure plain-HTML HTTP contract for humans and LLM agents**: `GET /` returns full rendered HTML on the first response; `POST /set_component_value` returns the updated HTML in **1 round-trip**. No empty shell, no 3-endpoint polling dance, no React/JS requirement.
3. **Stateless, standard Django deployment**: Zero in-memory cross-request state, zero sticky-session requirements, zero ASGI/WebSocket/SSE complexity. Works identically under `manage.py runserver`, multi-worker Gunicorn, and any container/PaaS where Django runs.
4. **Simpler, faster core**: Delete polling timers, AST block splitting, cooperative stop flags, `pick_a_strategy`, per-poll BeautifulSoup diffing, and `__builtins__` monkey-patching.

---

## System Overview

```mermaid
flowchart LR
    Client["Browser (htmx 4 innerMorph) or HTTP / LLM Agent"]
    Client -->|"GET / (full HTML page)"| Views["Django Views (2 endpoints)"]
    Client -->|"POST /set_component_value (returns #hs-app HTML)"| Views
    Views --> Session["Django Session Store (input values)"]
    Views --> Runner["Sync Script Runner (ContextVar scoped)"]
    Runner --> Proxy["hs / SlotHandle Facade"]
    Proxy --> Tree["Per-Request RenderTree (nav + main + Slots)"]
    Tree -->|"Plain semantic HTML"| Views
    Views -->|"200 OK (HTML)"| Client
```

---

## Request Flows

### Flow 1: Initial Page Load (`GET /`)

```mermaid
sequenceDiagram
    participant Client as Browser or LLM Agent (curl)
    participant Django as hs/views.py
    participant Runner as Sync Script Runner

    Client->>Django: GET /
    Django->>Django: Reset session (fresh visit)
    Django->>Runner: Execute script with fresh RenderTree + ContextVar
    Runner-->>Django: tree.render() -> nav + main HTML
    Django-->>Client: 200 OK — format_html.html with #hs-app pre-populated
```

- **Browsers** get immediate first-paint HTML with zero blank flash and zero follow-up `/run_hs` request.
- **LLM agents / `curl`** immediately see the rendered semantic HTML, controls, and `hx-post` endpoints on the very first `GET /`.

### Flow 2: Interaction (`POST /set_component_value`)

```mermaid
sequenceDiagram
    participant Client as Browser (htmx 4) or LLM Agent
    participant Django as hs/views.py
    participant Session as Django Session
    participant Runner as Sync Script Runner

    Note over Client: Browser shows #spinner and locks inputs while POST is in flight
    Client->>Django: POST /set_component_value?component_id=key (form data or multipart file)
    Django->>Session: Persist updated component value (or save uploaded file)
    Django->>Runner: Re-execute user script synchronously with fresh RenderTree
    Runner-->>Django: tree.render() -> updated nav + main HTML
    Django-->>Client: 200 OK — updated #hs-app inner HTML
    Note over Client: htmx 4 innerMorph updates #hs-app preserving focus/caret; hides #spinner and unlocks inputs
```

---

## HTTP Contract (2 Endpoints)

| Endpoint | Method | Behavior | Response |
| :--- | :--- | :--- | :--- |
| `/` | `GET` | Clears session for a fresh visit, executes the user script synchronously, and renders `format_html.html` with `#hs-app` populated. | Full HTML document (`200 OK`) |
| `/set_component_value?component_id=<key>` | `POST` | Saves `new_value` (or checkbox list / uploaded file) into `request.session`, executes the user script synchronously, and renders `#hs-app` inner HTML. | Plain HTML fragment (`<nav>...</nav><main>...</main>`) (`200 OK`) |

**Removed endpoints:** `/run_hs` and `/partial_or_full_html_content` are deleted.

---

## Core Design

### 1. Tree-Based Rendering (`hstream/tree.py`)

Replace the flat append-only `yattag.Doc` buffer with a small per-request node tree:

```python
@dataclass
class HtmlLeaf:
    html: str

@dataclass
class TagNode:
    tag: str
    attrs: tuple
    children: list[Node]
    child_counter: int = 0

@dataclass
class Slot:
    id: str
    mode: Literal["append", "replace"]  # "append" for main/nav, "replace" for placeholder()
    children: list[Node]
    child_counter: int = 0
```

- **`RenderTree`**:
  - Owns named root slots: `nav = Slot(id="hs-nav", mode="append")` and `main = Slot(id="hs-content", mode="append")`.
  - Maintains `active_stack: list[Slot | TagNode]`, initialized to `[main]`.
  - Tracks `seen_keys: set[str]` for **O(1) duplicate component key detection** (replacing BeautifulSoup HTML parsing).
  - Serializes to a single plain-HTML `#hs-app` inner fragment:
    ```html
    <nav class="container">
      <div id="hs-nav"><!-- nav slot children --></div>
    </nav>
    <main class="container" id="hs-content">
      <!-- main slot children -->
    </main>
    ```
- **Inline placeholders (`hs.placeholder()`)**:
  - Inserts a `Slot(id=..., mode="replace")` into the active node and returns a **`SlotHandle`**.
  - `SlotHandle` exposes the same component methods as `hs` (`p.markdown(...)`, `p.text_input(...)`, etc.), plus `p.clear()` and context manager support (`with p:` clears `p.children` on entry and appends all components created inside the `with` block into `p`).
  - Calling `p.markdown("A")` then `p.markdown("B")` replaces `p.children` in place—and calling it later in the script still renders at the original tree position (out-of-order fills).
- **Named nav region (`hs.nav_bar` & `hs.nav(...)`)**:
  - `hs.nav_bar` is a `SlotHandle` bound to `tree.nav`.
  - Existing `hs.nav([...])` writes directly into `tree.nav`—no hidden `<header style="display:none">`, no `hyperscript`.
  - If a rerun does not render a nav bar, `<div id="hs-nav"></div>` renders empty and `innerMorph` clears stale nav items automatically.
- **Raw HTML context manager (`with hs.html("section", ...):`)**:
  - Pushes a `TagNode` onto `active_stack` (instead of a flat `yattag` buffer), so placeholders created inside `with hs.html(...)` remain anchored inside that tag even if populated after the `with` block exits.
  - `yattag` is still used locally to escape attributes/text cleanly when rendering leaf components and `TagNode` wrappers.

### 2. Per-Request Isolation (`hstream/context.py`)

```python
_current_tree: ContextVar[RenderTree] = ContextVar("hs_current_tree")
_current_session: ContextVar[MutableMapping] = ContextVar("hs_current_session")
```

- `from hstream import hs` remains a module-level singleton **facade**—zero change to user scripts.
- All component calls delegate to `_current_tree.get()` and `_current_session.get()`.
- Each request binds fresh `ContextVar` tokens inside `try ... finally: reset(token)`:
  - Eliminates cross-request state leakage under concurrent users/agents.
  - Removes the `__builtins__["_hs_session"]` global monkey-patch.
  - Imported helper modules (e.g. `demo/nav_bar.py`) automatically target the active request's tree.

### 3. Deterministic Structural IDs (No `inspect.stack()`)

- Every `Slot` and `TagNode` increments its `child_counter` as components are added, producing stable path-based keys like `hs_main_0`, `hs_nav_0`, `hs_main_2_0`.
- Inside `"replace"` slots (`hs.placeholder()`), the counter resets to `0` on overwrite so replaced elements reuse the same container ID for clean `innerMorph` diffing.
- Explicit `key="..."` always overrides the generated key (recommended for stateful inputs whose position shifts conditionally).
- Loops, helper functions, and placeholder handles no longer collide on caller line numbers.

### 4. Single-Root `#hs-app` Frontend Shell (`hstream/templates/format_html.html`)

- **Single swap target (`#hs-app`)** using htmx 4 explicit inheritance:
  ```html
  <div id="hs-indicator" class="container">
    <img id="spinner" class="htmx-indicator" src="https://htmx.org/img/bars.svg" />
  </div>
  <div id="hs-app"
       hx-target:inherited="#hs-app"
       hx-swap:inherited="innerMorph"
       hx-indicator:inherited="#spinner">
    {{ app_html }}
  </div>
  ```
- **Why `#spinner` lives outside `#hs-app`**: htmx toggles `.htmx-request` on `#spinner` while a `POST` is in flight; keeping it outside `#hs-app` ensures `innerMorph` never interferes with indicator state.
- **Component markup simplifies**: Components no longer need `hx-swap="none"` workarounds—each input/button simply declares `hx-post="/set_component_value?component_id=<key>"` and inherits target/swap/indicator from `#hs-app`.
- **In-flight input locking & focus restoration**: Retained for htmx 4 (`htmx:before:request` / `htmx:finally:request`) so rapid clicks/typing don't double-submit and focused inputs keep focus + caret position after `innerMorph`.
- **Dropped completely**: `hyperscript.org@0.9.13`, `#run_hs_dummy`, `update_content_event`, `trigger_run_hs_event`, and the 50ms/200ms/300ms polling delays.

### 5. Error Handling

- Script exceptions during `GET /` or `POST /set_component_value` are caught inside the runner, appended as an `error_html.html` card into `tree.main`, and returned with status `200` (so htmx 4 morphs the error cleanly alongside any output rendered before the exception, and `ContextVar` tokens always reset in `finally`).
- Duplicate explicit keys append a clear duplicate-key error card directly from `RenderTree`.

---

## What Gets Removed

| Removed Piece | Location | Why it's gone |
| :--- | :--- | :--- |
| `/run_hs` & `/partial_or_full_html_content` views/routes | `hstream/django_server/hs/views.py`, `urls.py` | Replaced by synchronous `GET /` and `POST /set_component_value` |
| `pick_a_strategy`, `get_hs_ids_with_content`, `check_duplicate_ids_is_present` | `hstream/utils.py` | Replaced by htmx 4 `innerMorph` + `RenderTree.seen_keys` |
| `split_code_into_blocks` (AST block splitting) | `hstream/utils.py`, `views.py` | Only existed for cooperative mid-run cancellation; standard `compile` + `exec` is simpler and preserves full tracebacks |
| `refresh_session` / `get_session_var` / `set_session_var` polling helpers | `hstream/django_server/hs/session_utils.py` | No concurrent polling requests reading the same in-flight session |
| `__builtins__["_hs_session"]` monkey-patch | `hstream/django_server/hs/views.py` | Replaced by `ContextVar` |
| `inspect.stack()` caller-line keying | `hstream/components/components.py` | Replaced by structural path IDs on `RenderTree` |
| `hyperscript.org@0.9.13` & `nav` DOM teleport script | `format_html.html`, `components.py` | `hs.nav` renders directly into `tree.nav` (`#hs-nav`) |
| `#run_hs_dummy` & polling triggers/delays | `format_html.html` | Direct synchronous responses |
| `docs/contribution/update_strategies.md` | `docs/contribution/` | Strategy table no longer applies |

---

## Known Trade-offs & Future Extension Path

- **No live mid-run updates**: `p.markdown("Step 1"); sleep(3); p.markdown("Step 2")` shows `#spinner` for 3 seconds and then renders `"Step 2"`—`"Step 1"` is not streamed mid-request.
- **Request timeouts on very long scripts**: Scripts running longer than standard proxy timeouts (30–60s) will time out unless work is cached/offloaded.
- **Clean extension path if live streaming is ever needed**: Because `RenderTree` + `Slot` is transport-agnostic, an opt-in streaming primitive (`hs.stream(gen)` over SSE or a time-boxed async fallback) can be layered on later without changing the synchronous `GET /` / `POST` contract for normal apps and LLM agents.
