# HStream Architecture

HStream runs a linear Python script inside a small embedded Django app. Every
request runs the whole script synchronously into a per-request **render tree**
and returns plain semantic HTML. The browser uses **htmx 4** (`innerMorph`) to
apply the new HTML; any other HTTP client (an LLM agent, `curl`) reads the
same HTML directly.

See [`motivation.md`](./motivation.md) for why, and
[`test-overview.md`](./test-overview.md) for how it is tested.

---

## System Overview

```mermaid
flowchart LR
    Client["Browser (htmx 4 innerMorph) or HTTP / LLM Agent"]
    Client -->|"GET / (full HTML page)"| Views["Django views (2 endpoints)"]
    Client -->|"POST /set_component_value (returns #hs-app HTML)"| Views
    Views --> State["Signed state token (hidden hs_state field in the page)"]
    Views --> Runner["execute_user_script (compile + exec)"]
    Runner --> Facade["hs facade / SlotHandle"]
    Facade --> Tree["Per-request RenderTree (main + slots)"]
    Tree -->|"plain semantic HTML"| Views
    Views -->|"200 OK (HTML)"| Client
```

---

## Request Flows

### Initial page load (`GET /`)

```mermaid
sequenceDiagram
    participant Client as Browser or LLM agent
    participant Django as hs/views.py
    participant Runner as execute_user_script

    Client->>Django: GET /
    Django->>Runner: Run script with empty state and a fresh RenderTree
    Runner-->>Django: tree.render() = main HTML
    Django-->>Client: 200 OK: format_html.html with #hs-app filled in, ending in the signed hs_state field
```

The first response already contains the rendered app: no blank shell, no
follow-up request, no JavaScript needed to read it.

### Interaction (`POST /set_component_value`)

```mermaid
sequenceDiagram
    participant Client as Browser (htmx 4) or LLM agent
    participant Django as hs/views.py
    participant Runner as execute_user_script

    Note over Client: Browser shows #spinner and disables the component that posted
    Client->>Django: POST /set_component_value?component_id=key (new_value or file, hs_state)
    Django->>Django: Verify hs_state, store the new value in it (or save the upload under ./tmp)
    Django->>Runner: Rerun the script with that state and a fresh RenderTree
    Runner-->>Django: tree.render()
    Django-->>Client: 200 OK: #hs-app inner HTML with the new hs_state
    Note over Client: innerMorph updates #hs-app, keeping focus and caret
```

---

## HTTP Contract

Defined in `hstream/django_server/hs/urls.py`:

| Endpoint | Method | Behaviour | Response |
| :--- | :--- | :--- | :--- |
| `/` | `GET` | Runs the script with empty state, renders `format_html.html` with `#hs-app` filled in. | Full HTML document |
| `/set_component_value?component_id=<key>` | `POST` | Reads the state from the `hs_state` field, stores the value (see below), reruns the script. `400` without `component_id` or with a token this app didn't sign; no token means empty state. | `<main class="container" id="hs-content">…</main>`, then any page assets, then the new `hs_state` field |

The stored value is, in order of precedence: an uploaded file named
`new_value` (saved to `./tmp/<session folder>/<basename>`; the value is that
path); the list
of `new_value` fields when the form includes `hs_multiple` (multiselect, so
"none checked" is `[]`); otherwise `new_value` from the body, falling back to
`new_value` in the query string (buttons, checkboxes, nav items carry their
value in the URL).

Everything an agent needs is in the HTML: each control's `hx-post` URL, its
`name="new_value"` field or the value in its URL, the rendered output, and
`<input type="hidden" id="hs-state" name="hs_state" value="…">` to send back
with the next POST, as a form would. No cookies are used.

---

## Core Design

### 1. Render tree (`hstream/tree.py`)

- `HtmlLeaf` (escaped text or raw HTML), `TagNode` (an element with children)
  and `Slot` (a region: `mode="append"` for main, `"replace"` for
  placeholders).
- `RenderTree` owns one root slot, `main` (`#hs-content`), plus
  `active_stack` (where the next node goes, starting at `main`) and
  `seen_keys` (a `Counter` of component keys).
- `tree.tag(...)` attaches a `TagNode` when called and makes it the insertion
  point while its `with` block is open; `text`, `asis`, `attr`, `stag` and
  `line` mirror yattag's API. Attribute and text escaping use yattag's helpers.
- `render()` serialises main, and appends a duplicate-key error card
  if any key was used more than once. Page assets (`hs.page_asset(html)`:
  `<link>`/`<script>`/`<style>` a component needs, deduplicated) follow
  `</main>`, so a script asset runs after the app's elements are parsed.

### 2. Placeholders

- `hs.placeholder()` (alias `hs.empty()`) attaches a `"replace"` `Slot` at the
  current position and returns a `SlotHandle`. Calling any `hs` method on the
  handle clears the slot, renders into it, and restores the insertion point, so
  it can be filled out of order. `with handle:` clears it and collects
  everything rendered inside; `handle.clear()` empties it.
- There are no named regions: `hs.nav([...])` and `with hs.nav_bar:` render a
  `<nav>` where they are called. To put a nav bar somewhere else (typically the
  top, filled once later values are known), create a placeholder there and use
  `with header.nav_bar:`. A `SlotHandle` reads properties such as `nav_bar`
  inside its slot, so the `<nav>` is attached to the placeholder.
- A placeholder created inside `with hs.html(...)` lives in that `TagNode`, so
  it stays inside the element when filled later.

### 3. Per-request isolation (`hstream/context.py`)

- `_current_tree`, `_current_session` (the run's state dict; "session" is the
  internal name) and `_triggered_by` (the key of the
  component whose POST started the run) are `ContextVar`s. `run_context(tree,
  session, trigger)` binds them and always resets them in `finally`.
- `from hstream import hs` is a stateless facade: every call looks up the
  current tree and session. Concurrent requests (threads under `runserver` or
  Gunicorn) never share state, and helper modules imported by a script render
  into the request that is running them.
- Using `hs` outside a run raises a `RuntimeError` explaining why.

### 4. Components (`hstream/components/components.py`)

- `@component_wrapper` binds the call's arguments (so positional
  `default_value`s count), opens a `<div id="container_for_<key>">` container,
  reads the session value for the key, runs the rendering function inside the
  container, and returns the value through the function's formatter.
- **Keys are structural**: a component's key is its parent's path plus its
  index among the parent's element children (`hs_main_0`,
  `hs_main_2_0`). Clearing a placeholder resets its counter, so replaced
  content reuses the same ids and morphs in place. An explicit `key=` always wins and
  is recommended for inputs whose position depends on a condition.
- Built-ins: `markdown`, `text_input`, `number_input`, `select_box`,
  `multiselect`, `slider`, `checkbox`, `button`, `nav`, `pyplot`,
  `write_dataframe`, `file_upload`, `screenshot`, `html`, `grid`, `set_primary_color`
  (`styling_components.py`). See
  [`docs/features/components.md`](./docs/features/components.md).
- `@component` registers a user function on `Components`, so it works on `hs`
  and on placeholder handles. `@component(tag="x-y")` (and
  `component_wrapper(tag=...)`) makes the container that element instead of
  a `<div>`; the component sets its attributes with `self.attr(...)`. Custom
  elements use this so they stay direct children (slots, button groups).
- `hs.button` is an event, not state: it reads `True` only when
  `triggered_by()` is its key, so nothing is reset during render and a script
  that fails before the button can't leave a click pending.

### 5. Script runner (`hstream/runner.py`)

- `execute_user_script(path, session, trigger)` `compile`s the script with its
  real path (cached by mtime and size, so edits apply on the next interaction)
  and `exec`s it as `__main__` inside `run_context`. The script's directory is put on
  `sys.path` so sibling modules import as they would under `python app.py`.
- An exception stops the script: everything rendered before it stays, followed
  by an error card with the exception and the failing lines of the user's file.
  The response is still `200` so htmx swaps it in.
- It imports nothing from Django, so the browser build runs scripts through
  the same function.

### 6. State and uploads

- A run's state (component values, `hs.state`, the upload folder name) is a
  dict that travels **in the page**: the views sign it with Django's
  `signing.dumps(..., compress=True)` and append it to `#hs-app` as the
  hidden `hs_state` field; each POST sends it back. No cookies, no database,
  no migrations, and any process with the same `SECRET_KEY` can serve any
  request. Signed (tamper-proof) but not encrypted: a user can read their own
  values.
- Each tab (and each agent) carries its own state, so tabs don't overwrite
  each other, and there is no 4 KB cookie cap (the token is in the POST
  body). Opening the page again starts from empty state.
- The shell adds the field in `htmx:before:request`, which htmx 4 fires as a
  request leaves the `queue all` queue, after the previous response has been
  swapped. `hx-include` would read it when the request is queued (htmx
  collects form values before queueing), so a queued request would carry
  stale state.
- `hs.screenshot` reuses the upload path: the browser draws the target
  element to a PNG and posts it through a hidden file input
  (`components/screenshot.js`). Elements the DOM can't draw (WebGL viewers)
  get a stand-in from a package: it pushes `{selector, still(el, scale)}` onto
  `window.hsScreenshotStills`, as `hstream-3d` does.
- Uploads go to `./tmp/<random per-session folder>/<basename>`. `file_upload`
  returns that path, and only if it points at a file in the current session's
  folder, so a hand-made POST can't make a script open some other file.
  A page's state never says it has ended, so each upload sweeps folders
  untouched for a day.

### 7. Frontend shell (`hstream/templates/format_html.html`)

- Pico CSS `2.1.1` and htmx `4.0.0` from CDNs, both pinned; the spinner is an
  inline SVG; no build step, no other JavaScript
  library in the shell. A component can add one as a page asset on pages that
  use it (`hs.screenshot` loads modern-screenshot).
- `#spinner` sits outside `#hs-app` so morphing never touches it.
- `#hs-app` declares, for every component inside it,
  `hx-target:inherited="#hs-app"`, `hx-swap:inherited="innerMorph"`,
  `hx-indicator:inherited="#spinner"` and
  `hx-sync:inherited="#hs-app:queue all"`. Queueing sends requests one at a
  time, so each sees the session the previous one saved (typing in a box and
  then clicking a button posts both, in order).
- **Custom elements** (any tag with a `-`) change their own attributes in the
  browser: an opened `<wa-details>` gets `open`, components add `role`/`aria-*`.
  A second inline script (an htmx extension on `htmx:before:morph:attr`)
  records what the server sent for each custom element and applies a changed
  attribute only when the server's value differs from what it last sent, so
  morphs keep browser-side state while server changes still win. Elements a
  component library gives auto ids (`wa-tab-1`) need a server-side id to be
  paired by the morph; component packages render one.
- A small inline script disables the element whose request is in flight (no
  double-submitted buttons), restores its focus and caret afterwards, and turns
  Enter in an input into a blur (which posts it) instead of a native form
  submit.

### 8. Component packages (`hstream/plugins.py`)

- A package registers a `ComponentNamespace` (`register_namespace("wa",
  WebAwesome())` makes `hs.wa.*`) or top-level `@component`s when it is
  imported, and declares an entry point in the `hstream.components` group.
- `hs.__getattr__` runs only for names `hs` doesn't define: the first miss
  imports every entry point (`load_plugins()`, once; a failing plugin is
  logged, not raised; `HSTREAM_DISABLE_PLUGINS=1` skips them), then looks
  again. Plugins cost nothing until a script uses one.
- `from hstream import wa` returns the same namespace (a module-level
  `__getattr__`; submodule names are left to the import system and never
  load plugins).
- `SlotHandle` wraps a namespace it is asked for, so `p.wa.button(...)`
  renders into the placeholder.
- `hstream-webawesome/` is one such package (`hstream[webawesome]`): its
  components are generated from Web Awesome's `custom-elements.json`. See
  [its README](./hstream-webawesome/README.md). `hstream-3d/`
  (`hstream[3d]`) is another: `<model-viewer>` and Babylon Viewer as
  `viewer3d.*`, posting click picks as JSON ([README](./hstream-3d/README.md)).
  `hstream-outline/` (`hstream[outline]`) adds `hs.outline`, a Workflowy-style
  outliner: a Lit element in a shadow root that posts its tree as JSON, built
  from TypeScript into a committed file ([README](./hstream-outline/README.md)).

### 9. Browser build (`hstream/browser/`)

- `hstream build app.py` writes a static site: the same `format_html.html`
  shell (with a loading line in `#hs-app`), `hstream_browser.js`, the script,
  and a zip of the `hstream` package without `django_server` (plus vendored
  `yattag`), plus every installed `hstream.components` plugin package and a
  `bundled_plugins.json` listing them; `runtime.py` imports those modules at
  start-up, since Pyodide has no entry-point metadata.
- In the page, Pyodide loads the package. `hstream_browser.js` replaces htmx's
  `ctx.fetch` for `/set_component_value`: it stores the value with the same
  rules as the view (file, `hs_multiple` list, body, URL) in a dict session,
  calls `runtime.run_script(path, key)` (`execute_user_script`), and answers with a
  synthetic `Response` that htmx morphs into `#hs-app`. See
  [`docs/features/browser.md`](./docs/features/browser.md).

### 10. State and caching (`hstream/state.py`)

- `hs.state` is a `MutableMapping` over the current session, under
  `hs_state:<name>` keys so it never collides with component keys. Values
  are checked with `json.dumps` on assignment (the state token is JSON). The
  token is built after the run, so in-place changes are kept.
- `@hs.cache` keeps results in a module-level dict in the process, keyed by
  a hash of the function's source (stable across reruns, which redefine the
  function) and of its pickled arguments. A lock guards the dict; the call
  itself runs outside it. Optional `ttl` and LRU `max_entries`.

---

## Trade-offs

- **No mid-run updates.** The response is sent when the script finishes;
  long-running work shows the spinner until then.
- **Request timeouts.** Scripts that run longer than a proxy timeout (30-60s)
  need their work cached or moved elsewhere.
- **Positional keys shift.** Without `key=`, an input below conditional content
  changes key (and loses its value) when that content appears or disappears.
- **Extension path.** `RenderTree` is transport-agnostic, so an opt-in streaming
  primitive (e.g. over SSE) could be added later without changing the `GET /` /
  `POST` contract.

---

## Deployment

- `hstream run <file.py>` sets `HS_FILE_TO_RUN` to the script's absolute path
  and starts Django's `runserver`. When `PORT` is set (deploys) it binds
  `0.0.0.0:$PORT` with `--noreload`: one process, no autoreloader. There is
  nothing to migrate.
- Environment: `HS_SECRET_KEY` signs state tokens (without it each run makes
  a random key, so open pages get a `400` and must reload after a restart;
  set it in deploys and whenever several processes serve one app). `HS_DEBUG=1` turns on Django's debug pages
  (off by default; script errors are shown as error cards either way).
- `hstream deploy <file.py>` writes a minimal `Dockerfile` (installs `hstream`,
  `ENV PORT=8000`, exec-form `CMD ["hstream", "run", "<file.py>"]`) and refuses
  to overwrite an existing one. `root/wsgi.py` is available for running under
  a WSGI server such as Gunicorn instead.
- Runtime dependencies: `django`, `yattag`, `markdown`, `click`.

---

## Key Files

| File | Description |
| :--- | :--- |
| `hstream/__init__.py` | Exports the `hs` facade and the `@component` decorator. |
| `hstream/hs.py` | The `hs` facade class: components plus `placeholder()`/`empty()` and `nav_bar`. |
| `hstream/tree.py` | `RenderTree`, `TagNode`, `Slot`, `HtmlLeaf`, `TagContext`, `SlotHandle`. |
| `hstream/state.py` | `hs.cache` (process-wide memoization) and `hs.state` (per-session dict). |
| `hstream/context.py` | `ContextVar`s for the current tree and session, `run_context`. |
| `hstream/components/components.py` | Built-in components, `@component_wrapper`, `@component`, the yattag-style builder API (`tag`, `text`, `doc`). |
| `hstream/components/styling_components.py` | `set_primary_color` (Pico CSS variable overrides). |
| `hstream/template.py` | Loads the page shell and error card templates. |
| `hstream/templates/format_html.html` | Page shell: Pico, htmx 4, `#hs-indicator`, `#hs-app`, the in-flight/Enter script. |
| `hstream/templates/error_html.html` | Error card. |
| `hstream/runner.py` | `execute_user_script`: runs a script into a fresh `RenderTree`, error cards. No Django. |
| `hstream/django_server/hs/views.py` | `index`, `set_component_value`. |
| `hstream/django_server/hs/urls.py` | Routes for `/` and `/set_component_value`. |
| `hstream/django_server/root/settings.py` | Embedded Django settings (no sessions or cookies, no database, `DEBUG`/`SECRET_KEY` from env, CSRF middleware off, `ALLOWED_HOSTS = ["*"]`). |
| `hstream/plugins.py` | `ComponentNamespace`, `register_namespace`, entry-point loading (`hstream.components`). |
| `hstream-webawesome/` | Separate package: Web Awesome components as `hs.wa.*` (generator in `scripts/generate.py`). |
| `hstream-3d/` | Separate package: 3D viewers with click picking and annotations as `hs.viewer3d.*`. |
| `hstream-outline/` | Separate package: `hs.outline`, a Workflowy-style outliner (Lit custom element; `frontend/` builds `hs-outline.js`). |
| `hstream/uploads.py` | Per-session upload folders under `./tmp/` and the check that `file_upload` only returns this session's files. |
| `hstream/cli.py`, `hstream/run.py` | `hstream run`, `init`, `deploy`, `build`. |
| `hstream/browser/` | `hstream build`: `build.py` (static site), `runtime.py` (Pyodide side), `hstream_browser.js`. |
| `hstream/examples/example.py` | The app `hstream init` copies into the current directory. |
