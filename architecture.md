# HStream Architecture

HStream runs a linear Python script inside a lightweight, embedded Django application and renders interactive updates to the browser (or any HTTP client) as plain semantic HTML powered by **htmx 4** (`innerMorph`).

---

## System Overview

```mermaid
flowchart LR
    CLI["CLI: hstream run script.py"] --> Django["Embedded Django Server"]
    Django --> Views["hs/views.py (4 HTTP endpoints)"]
    Views --> Session["SQLite Session Store (db.sqlite3)"]
    Views --> Runner["AST Block Runner (exec)"]
    Runner --> HS["hs Singleton (Components + Yattag HSDoc)"]
    HS --> Diff["Diff Strategy Engine (pick_a_strategy)"]
    Diff --> Browser["Browser (Pico CSS v2 + htmx 4 innerMorph)"]
    Browser -->|"POST /set_component_value"| Views
```

---

## Execution Flows

### Flow 1: Startup & Initial Page Load

```mermaid
sequenceDiagram
    participant CLI as hstream CLI
    participant Django as Django Server
    participant Browser as Browser (htmx 4)

    CLI->>Django: manage.py migrate (SQLite sessions)
    CLI->>Django: Set HS_FILE_TO_RUN & start runserver (PORT or 8000)
    Browser->>Django: GET /
    Django-->>Browser: format_html.html (Pico CSS v2, htmx 4.0.0, hyperscript 0.9.13)
    Note over Browser: #run_hs_dummy fires on load (0ms); #hs-content polls on load (50ms)
    Browser->>Django: GET /run_hs
    Django->>Django: Split script into AST blocks & exec with _hs_session
    Django-->>Browser: Rendered HTML + HX-Trigger: update_content_event
    Browser->>Django: GET /partial_or_full_html_content
    Django-->>Browser: HTML response (strategy selected by pick_a_strategy)
    Note over Browser: #hs-content swaps via hx-swap="innerMorph"
```

### Flow 2: User Interaction & htmx 4 Morph Loop

```mermaid
sequenceDiagram
    participant User as User / HTTP Client
    participant Browser as Browser (htmx 4 + Polyfill)
    participant Django as hs/views.py
    participant Session as SQLite Session

    User->>Browser: Types / selects / clicks / uploads file
    Browser->>Django: POST /set_component_value?component_id=key
    Django->>Session: Request stop of any in-flight script run
    Django->>Session: Save new value (or save uploaded file to tmp/)
    Django-->>Browser: 200 OK (HX-Reswap: none, HX-Trigger: trigger_run_hs_event)

    Note over Browser: Polyfill locks inputs/buttons on htmx:before:request and saves focus/caret
    Browser->>Django: GET /run_hs
    Django->>Django: Re-execute user script block-by-block
    Django->>Session: Store hs_html & clear hs.doc
    Django-->>Browser: HTML + HX-Trigger: update_content_event
    Note over Browser: Polyfill unlocks inputs/buttons on htmx:finally:request and restores focus/caret

    Browser->>Django: GET /partial_or_full_html_content
    Django->>Django: check_duplicate_ids_is_present() & pick_a_strategy()
    alt 1_full_replace (script finished or first render)
        Django-->>Browser: Full HTML (morphed into #hs-content via innerMorph)
    else 2_nothing (unchanged)
        Django-->>Browser: HX-Reswap: none
    else 3_partial_replace (running & subset of existing IDs changed)
        Django-->>Browser: HX-Target: #<id>, HX-Reswap: innerHTML
    else 4_partial_append (running & new blocks appended)
        Django-->>Browser: HX-Reswap: beforeend (delta HTML)
    end
```

---

## HTTP Endpoints

Defined in `hstream/django_server/hs/urls.py` (mounted at `/` by `hstream/django_server/root/urls.py`):

| Endpoint | View | Purpose |
| :--- | :--- | :--- |
| `GET /` | `views.index` | Clears the session, stops any running script, resets HTML buffers, and serves the shell page (`hstream/templates/format_html.html`). |
| `GET /run_hs` | `views.run_hs` | Executes `HS_FILE_TO_RUN` block-by-block, stores output in `request.session["hs_html"]`, clears the `hs` document, and triggers `update_content_event`. Exceptions are rendered inline via `error_html.html`. |
| `GET /partial_or_full_html_content` | `views.partial_or_full_html_content` | Compares `hs_html` vs. `hs_html_last_sent` via `pick_a_strategy` and returns the appropriate HTML/headers. While `hs_script_running` is `True`, re-triggers `update_content_event` for progressive updates. |
| `POST /set_component_value` | `views.set_component_value` | Stops any in-flight script run, stores the submitted component value (or saves `request.FILES["new_value"]` into `tmp/` and stores the filename), and returns `HX-Trigger: trigger_run_hs_event` with `HX-Reswap: none`. |

---

## Core Mechanisms

### 1. Script Execution & Session Coordination
- **AST block splitting** (`hstream/utils.py:split_code_into_blocks`): Parses the user script into top-level AST statements, compiles each with filename `HS_STREAM_USER_FILE_LINE_<n>`, and `exec`s them sequentially in a shared namespace.
- **Cooperative cancellation**: Before each block, the runner checks `hs_script_should_stop` in the session so a new user interaction can interrupt a long-running script cleanly.
- **Session injection & refresh**: `request.session` is injected as `_hs_session` in `__builtins__`. Because `/run_hs`, `/partial_or_full_html_content`, and `/set_component_value` run concurrently across separate requests, `session_utils.py:get_session_var` reloads the SQLite-backed `SessionStore` on read so requests observe fresh state.
- **Document reset**: After each run completes, `hs.clear()` resets the underlying Yattag document to avoid ghost elements on the next run.

### 2. Component & Rendering Model
- **`hs` singleton** (`hstream/__init__.py`, `hstream/hs.py`): Combines `Components` and `StyledComponents` around `HSDoc` (a `yattag.Doc` subclass).
- **Deterministic IDs (`@component_wrapper`)**: If no explicit `key=` is passed, `get_key_based_on_call` inspects the Python call stack for `HS_STREAM_USER_FILE` frames and builds a stable key from the compiled block/line. Each component is wrapped in `<div id="container_for_<key>" hx-trigger="none">`.
- **Built-in components** (`hstream/components/components.py`, `styling_components.py`): `markdown`, `text_input`, `number_input`, `select_box`, `multiselect`, `slider`, `checkbox`, `button`, `nav` (uses hyperscript to move into `#hs-nav`), `pyplot` (base64 PNG `<img>`), `write_dataframe` (pandas HTML table), `file_upload`, `html` (raw Yattag tag context manager), `grid`, and `set_primary_color` (Pico CSS variable override).
- **Custom components**: Users can register custom components on `Components` with the `@component` decorator (`from hstream import component`).

### 3. Diff Strategies & htmx 4 Morphing
`pick_a_strategy(prev_html, new_html, hs_script_running)` selects one of four update paths (detailed in `docs/contribution/update_strategies.md` and `docs/contribution/htmx4_morphing_assessment.md`):

- `1_full_replace`: Used when the script has finished or on initial render. `#hs-content` swaps with htmx 4's built-in `hx-swap="innerMorph"`, which reconciles DOM nodes by ID while protecting focused inputs and preserving unfocused input values.
- `2_nothing`: Returned when HTML is unchanged (`HX-Reswap: none`).
- `3_partial_replace`: Used while a script is still running and existing `container_for_HSSTREAMUSERFILELINE...` nodes change, targeting individual changed containers (`HX-Target: #<id>`, `HX-Reswap: innerHTML`).
- `4_partial_append`: Used while a script is still running and new blocks have been appended (`HX-Reswap: beforeend`).

### 4. Frontend Shell (`hstream/templates/format_html.html`)
- Loads **Pico CSS v2**, **htmx `4.0.0`** (core `innerMorph`, no idiomorph extension), and **hyperscript `0.9.13`**.
- Includes an inline **`hx-disabled-elt` polyfill** (since htmx 4 removed the attribute) listening on `htmx:before:request` / `htmx:finally:request` to disable `input[type='text'], button` during in-flight `/run_hs` requests and restore focus + caret position once settled.
- Intercepts `Enter` keydown on `<input>` elements (blurring instead of triggering a native full-page form submit).

---

## Deployment Model

HStream is packaged as a standard Python package with minimal runtime dependencies (`django`, `yattag`, `markdown`, `beautifulsoup4`, `click`) and an embedded Django server:

- `hstream run <file.py>` runs Django migrations, sets `HS_FILE_TO_RUN`, and starts the server (respecting the `PORT` environment variable, binding `0.0.0.0:$PORT` when set).
- `hstream deploy <file.py>` generates a minimal `Dockerfile` that installs `hstream` and runs `hstream run <file.py>`, making it straightforward to deploy anywhere Django/Docker apps run.

---

## Key File Descriptions

| File | Description |
| :--- | :--- |
| `hstream/__init__.py` | Package entry point; instantiates and exports the `hs` singleton and `@component` decorator. |
| `hstream/cli.py` | Click CLI exposing `hstream run`, `hstream init`, and `hstream deploy`. |
| `hstream/run.py` | Launches the embedded Django server (`manage.py migrate` + `runserver`) with `HS_FILE_TO_RUN` and optional `PORT`. |
| `hstream/hs.py` | Defines `HSDoc` (Yattag `Doc` subclass) and the `hs` class combining `Components` and `StyledComponents`. |
| `hstream/components/components.py` | Core UI components, `@component_wrapper` (auto-keying, session reads, container wrapping), and `@component` registration decorator. |
| `hstream/components/styling_components.py` | `StyledComponents` mixin providing typed Pico CSS color/property overrides (`set_primary_color`). |
| `hstream/utils.py` | AST block splitter (`split_code_into_blocks`), duplicate ID detection, component HTML extraction, and `pick_a_strategy`. |
| `hstream/template.py` | Loads `format_html.html` and `error_html.html` templates. |
| `hstream/templates/format_html.html` | Base HTML shell: Pico CSS v2, htmx 4.0.0 (`innerMorph`), hyperscript 0.9.13, `hx-disabled-elt` polyfill, and `#run_hs_dummy` / `#hs-content` / `#hs-nav` scaffolding. |
| `hstream/templates/error_html.html` | Styled error card fragment appended when script execution fails or duplicate IDs are detected. |
| `hstream/django_server/hs/views.py` | Django views implementing the four HTTP endpoints and the AST block execution loop. |
| `hstream/django_server/hs/urls.py` | URL routing for `/`, `/run_hs`, `/partial_or_full_html_content`, and `/set_component_value`. |
| `hstream/django_server/hs/session_utils.py` | Helpers to refresh and persist Django's SQLite session store across concurrent requests. |
| `hstream/django_server/root/settings.py` | Embedded Django configuration (SQLite sessions, CSRF middleware disabled for direct component POSTs, `ALLOWED_HOSTS = ["*"]`). |
