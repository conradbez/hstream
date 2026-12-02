# Test Overview (`test-overview.md`)

Testing strategy, test matrix, and specific edge cases for HStream's target architecture ([`target-architecture.md`](./target-architecture.md)).

Because HStream serves **both humans in browsers (htmx 4)** and **LLM agents / plain HTTP clients**, the test suite is deliberately layered across **4 strategies** instead of pushing everything through slow Playwright tests.

---

## Test Strategies (4 Layers)

| Layer | Tooling | Speed | What It Proves | What It Does *Not* Prove |
| :--- | :--- | :--- | :--- | :--- |
| **1. Unit** | `pytest` (pure Python, no Django/server) | ~ms | `RenderTree`, `Slot`, `TagNode`, `SlotHandle`, `ContextVar` isolation, structural path IDs, duplicate-key errors, component HTML escaping & formatting functions, custom `@component`. | HTTP routing, Django sessions, htmx DOM morphing. |
| **2. In-Process HTTP** | `pytest` + Django `Client` (no subprocess, no browser) | ~10ms/test | Exact HTTP contract (`GET /`, `POST /set_component_value`), session persistence & reset, multipart file uploads, error cards, concurrent sessions, and **LLM-agent plain-HTML round-trips**. | Real browser JS/htmx 4 behavior, focus/caret, CSS visibility, CLI startup. |
| **3. Live HTTP / `curl`** | `curl` (or `urllib`/`httpx`) against real `hstream run` process | ~1–2s | End-to-end CLI startup (`hstream run`, `PORT`, paths with spaces), real cookie-jar round-trips, plain-HTML self-describing agent workflow with **zero JavaScript**. | Browser DOM morphing, focus preservation, visual layout. |
| **4. Browser E2E** | `pytest` + Playwright Chromium against real server | ~2–5s/test | Real htmx 4 `innerMorph` behavior, focus & caret preservation, Enter-key submit blocking, `#spinner` indicator, in-flight input locking, `#hs-nav` visibility, file picker, matplotlib PNG rendering, zero JS errors. | Fast granular unit edge cases (too slow to duplicate here). |

---

## Master Table of Tests to Write

### A. `RenderTree`, `Slot`, `hs.placeholder()`, and `hs.html()`

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-TREE-01` | Basic `hs.placeholder()` single-element overwrite | Unit, HTTP, Playwright | `p = hs.placeholder(); p.markdown("A"); p.markdown("B")` → `"A"` is completely replaced by `"B"`; `"A"` does not appear in HTML; wrapper keeps a single stable `id`. |
| `T-TREE-02` | Multiple consecutive overwrites on same placeholder | Unit | 5 overwrites in a loop → only the 5th value renders; child counter resets so container ID stays stable across overwrites. |
| `T-TREE-03` | Out-of-order fill (reserve at top, write at bottom) | Unit, HTTP, Playwright | `top = hs.placeholder(); hs.markdown("Middle"); top.markdown("Top")` → `"Top"` appears **before** `"Middle"` in DOM order. |
| `T-TREE-04` | Multi-element placeholder via `with p:` | Unit, Playwright | `with p: hs.markdown("1"); hs.markdown("2")` renders both inside `p`; a second `with p: hs.markdown("3")` replaces both `"1"` and `"2"` with `"3"`. |
| `T-TREE-05` | `p.clear()` empties placeholder | Unit, Playwright | `p.markdown("Temp"); p.clear()` → placeholder container exists (or empty) and `"Temp"` is removed; subsequent `p.markdown("Back")` re-populates it cleanly. |
| `T-TREE-06` | Empty placeholder never filled | Unit, HTTP | `p = hs.placeholder()` with no writes → valid HTML, no crash, no `None` text leaked. |
| `T-TREE-07` | Placeholder inside `with hs.html("section"):` | Unit, Playwright | `with hs.html("section"): p = hs.placeholder()` followed *after* the `with` block by `p.markdown("Inside")` → `"Inside"` renders **inside** `<section>...</section>`. |
| `T-TREE-08` | Nested placeholders (`p1` contains `p2`) | Unit | `with p1: p2 = hs.placeholder(); hs.markdown("Sibling")` then `p2.markdown("Inner")` → `"Inner"` renders before `"Sibling"` inside `p1`; `p1.clear()` clears both. |
| `T-TREE-09` | Structural path IDs in loops & helper functions | Unit, HTTP | `for i in range(3): hs.text_input(f"Row {i}")` → 3 distinct deterministic IDs (`hs_main_0`, `hs_main_1`, `hs_main_2`), no duplicate-ID error, each input round-trips independently. |
| `T-TREE-10` | Explicit `key=` override & duplicate-key error | Unit, HTTP | Two components with same explicit `key="dup"` → `RenderTree` records duplicate-key error card cleanly without crashing or needing BeautifulSoup. |
| `T-TREE-11` | Conditional branch shifts with explicit `key=` | HTTP, Playwright | Toggling a checkbox inserts a markdown block above `hs.text_input("Name", key="name")` → typed value for `"name"` survives because explicit key is stable. |

### B. Nav Bar & Named Regions (`#hs-nav`)

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-NAV-01` | `hs.nav(...)` renders visibly inside `#hs-nav` | HTTP, Playwright | `#hs-nav nav li a` has expected items and is **visible** (`to_be_visible()`), **not** inside `#hs-content`, and **no** `hyperscript` script tag is loaded. *(Un-xfails `test_nav_is_visible_to_the_user`.)* |
| `T-NAV-02` | Clicking nav item switches page & persists selection | HTTP, Playwright | Clicking `"About"` posts `new_value=About` and renders `"PAGE=About"` in `#hs-content` while keeping nav visible in `#hs-nav`. |
| `T-NAV-03` | Custom nav content via `with hs.nav_bar:` | Unit, Playwright | `with hs.nav_bar: hs.markdown("**Brand**"); hs.button("Logout")` renders both inside `#hs-nav`, separate from `#hs-content`. |
| `T-NAV-04` | Out-of-order write to `hs.nav_bar` | Unit, HTTP | Writing to `hs.nav_bar` at the *end* of the script (e.g., showing computed item count in nav) still renders inside `#hs-nav` at the top of the page. |
| `T-NAV-05` | Stale nav clears when omitted on rerun | HTTP, Playwright | Page 1 renders `hs.nav_bar`; interaction switches to state without nav → `<div id="hs-nav"></div>` becomes empty after `innerMorph` (no ghost nav items). |
| `T-NAV-06` | Callable items in `hs.nav([fn, "Home"])` | Unit, Playwright | Preserves existing support for function items inside `hs.nav(...)` (`demo/nav_bar.py` pattern). |

### C. Core Components & Input Round-Trips

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-COMP-01` | `markdown` (strings, numbers, inline HTML/markdown) | Unit, HTTP | `hs.markdown("**bold**")` renders `<strong>bold</strong>`; special characters & non-strings (`hs.markdown(2 + 2)`) handled safely. |
| `T-COMP-02` | `text_input` default, placeholder, empty string, special chars | HTTP, Playwright | Default value vs. `placeholder`; quotes/HTML chars (`<script>alert(1)</script>`, `"a&b"`) are safely escaped in `value` attribute; clearing input back to `""` persists `""` (doesn't revert to `default_value`!). |
| `T-COMP-03` | `number_input` int/float/negative/zero/empty | HTTP, Playwright | `0` is falsy in Python—verify `default_value=0` and entering `0` returns `"0"`/`0` rather than falling back to default; negative numbers and empty input don't crash. |
| `T-COMP-04` | `select_box` selection & `selected` attr | HTTP, Playwright | Selecting option 2 persists across subsequent interactions on *other* widgets and keeps `<option selected>` synced. |
| `T-COMP-05` | `multiselect` render, submit multiple, uncheck all | HTTP, Playwright | Checking 2 options returns `['Red', 'Green']`; unchecking all returns `[]` (not `None`!). *(Fixes and un-xfails `test_multiselect_submit_round_trips_selection`.)* |
| `T-COMP-06` | `slider` min/max/default & value update | HTTP, Playwright | Renders `<input type="range" min=... max=... value=...>`; posting new value updates output and preserves slider position. |
| `T-COMP-07` | `checkbox` toggle True → False → True | HTTP, Playwright | Unchecking sends `"false"` (not missing key) and returns Python `False` (`bool`), not string `"false"`. |
| `T-COMP-08` | `button` one-shot semantics | HTTP, Playwright | Returns `False` on initial load; `True` on the click POST; **automatically resets to `False`** on the next unrelated interaction (e.g., typing in a text box doesn't re-trigger the button). |
| `T-COMP-09` | `pyplot` PNG data URI & non-empty image | HTTP, Playwright | `<img src="data:image/png;base64,...">` decodes to valid PNG (`\x89PNG`), `len > 1000`, height attribute set. |
| `T-COMP-10` | `write_dataframe` table structure & striped flag | Unit, Playwright | Renders `<table>` with exact headers & cell values; empty DataFrame renders without error; `striped=True` applies class properly. |
| `T-COMP-11` | `file_upload` upload, filename return, Remove button | HTTP, Playwright | `multipart/form-data` upload stores file, returns filename, swaps input for `Current file: <name>` + `Remove` button; clicking `Remove` clears session value to `None` and restores `<input type="file">`. Edge case: filename with spaces / path traversal attempt (`../../evil.txt`) is sanitized to basename! |
| `T-COMP-12` | `set_primary_color` styling override | Unit, Playwright | Emits valid `<style>` block with `--pico-...` CSS variable for light/dark theme; does not leak `"Test"` debug text (note existing `self.text("Test")` in `styling_components.py:188`!). |
| `T-COMP-13` | Custom `@component` decorator | Unit, HTTP | Custom `@component` works on both `hs.my_comp(...)` and `p.my_comp(...)` (`SlotHandle`), receives auto-generated key and session value, and returns formatted value. |

### D. Pure Synchronous HTTP & LLM-Agent Interop (No Browser)

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-HTTP-01` | `GET /` returns full rendered HTML immediately | HTTP, `curl` | Status `200`, contains `<!DOCTYPE html>`, `#hs-nav`, `#hs-content`, and the script's rendered text—**without** executing any JavaScript or calling a second endpoint. |
| `T-HTTP-02` | `POST /set_component_value` returns updated HTML in 1 hop | HTTP, `curl` | Single `POST` with session cookie returns `200` with updated `#hs-nav` + `#hs-content` HTML reflecting the new value immediately. |
| `T-HTTP-03` | End-to-end LLM-agent workflow (HTML discovery → POST → HTML read) | HTTP, `curl` | Agent fetches `GET /` (saves cookie), parses `hx-post="/set_component_value?component_id=..."` directly from `<input>`/`<button>` markup (no hardcoded keys!), `POST`s input, reads plain semantic HTML output back, clicks nav to change page, reads new page HTML. |
| `T-HTTP-04` | Session reset on fresh `GET /` | HTTP, `curl` | After `POST` sets `name="Alice"`, a fresh `GET /` resets session back to default state (matching browser refresh expectations). |
| `T-HTTP-05` | Missing / unknown `component_id` on `POST` | HTTP | `POST /set_component_value` without `component_id` returns a clean `400` (or safe fallback) instead of a 500 traceback. |
| `T-HTTP-06` | `GET /run_hs` & `/partial_or_full_html_content` removed | HTTP | Confirm obsolete polling endpoints return `404` once deleted. |

### E. Concurrency, Request Isolation & Error Handling

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-CONC-01` | Two concurrent users/agents with separate sessions | HTTP (threaded), `curl` | Client A sets `name="Alice"` and Client B sets `name="Bob"` concurrently across threads (with a small `sleep(0.1)` inside the script to force overlap) → Client A only ever sees `"Alice"`, Client B only ever sees `"Bob"`; zero HTML or session cross-contamination. |
| `T-CONC-02` | `ContextVar` cleanup on exception | Unit, HTTP | Script raises `ZeroDivisionError` mid-run → `error_html.html` card is rendered with line/traceback context, any content rendered *before* the crash is still visible, and the **next** request runs cleanly with a fresh `RenderTree` (no leaked nodes or stuck context). |
| `T-CONC-03` | Script syntax error or missing `from hstream import hs` | HTTP | Clean error card rendered (not blank page or unhandled 500). |
| `T-CONC-04` | Empty script file | HTTP | Returns empty `#hs-content` cleanly with `200 OK` and no crash. |
| `T-CONC-05` | Multi-module user app (`demo/nav_bar.py` import pattern) | HTTP, Playwright | Helper module imported by user script calls `hs.markdown(...)` / `hs.placeholder()` and writes into the active request's `ContextVar` tree without ghost elements on rerun. |

### F. Browser & htmx 4 Edge Cases (Playwright Only)

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-UI-01` | Focused input preserves focus & caret across `innerMorph` | Playwright | Focus input A, trigger update (or type mid-flight), confirm `document.activeElement` remains input A and caret/typed text isn't clobbered. |
| `T-UI-02` | Unfocused input preserves value across unrelated swap | Playwright | User types in input A (not yet submitted), clicks button B → `innerMorph` updates output without wiping input A's typed value. |
| `T-UI-03` | Pressing `Enter` inside `<form><input>` does not reload page | Playwright | `Enter` blurs/submits via htmx rather than triggering native browser navigation (verify `window.__marker` set before Enter still exists after). |
| `T-UI-04` | `#spinner` shows during slow script and hides after | Playwright | Script with `time.sleep(0.8)` → clicking button makes `#spinner` visible (`opacity: 1` / `.htmx-request`) while in flight, then hidden once response morphs; `#spinner` DOM node is not destroyed by morph. |
| `T-UI-05` | In-flight input/button locking prevents double-submit | Playwright | During a slow `0.8s` button handler, inputs/buttons are `disabled` while POST is in flight and re-enabled once settled. |
| `T-UI-06` | Zero JS console errors & no 404 asset requests | Playwright | Attach `page.on("pageerror")` and `page.on("response")` listeners across E2E tests to catch broken CDN URLs, missing htmx 4 attrs, or JS exceptions automatically. |
| `T-UI-07` | Browser reload (`page.reload()`) resets session cleanly | Playwright | Enter value, confirm rendered, `page.reload()`, confirm app returns to default value. |

### G. CLI & Packaging

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-CLI-01` | Script path containing spaces (`demo/file upload.py`) | Live HTTP / `curl` | `hstream run "demo/file upload.py"` starts and serves `200 OK`. |
| `T-CLI-02` | Custom `PORT` environment variable | Live HTTP / `curl` | `PORT=9123 hstream run ...` binds `0.0.0.0:9123` and serves `200 OK`. |
| `T-CLI-03` | `hstream deploy` Dockerfile generation & overwrite guard | Unit (`click.testing.CliRunner`) | Generates valid `Dockerfile` in `tmp_path`; refuses to overwrite existing `Dockerfile` with non-zero/error message. |
| `T-CLI-04` | `eject` command is removed | Unit (`CliRunner`) | `hstream eject` fails as unknown command (`exit_code != 0`). |

---

## Example `curl` Agent Interop Test (`T-HTTP-03`)

This is the exact plain-HTTP workflow HStream guarantees for LLM agents—no browser, no JS, no extra API wrapper:

```bash
COOKIE_JAR=$(mktemp)

# 1. Agent fetches initial page (plain semantic HTML + session cookie)
HTML=$(curl -sS -c "$COOKIE_JAR" http://127.0.0.1:9000/)
echo "$HTML" | grep -q "What's your name?"

# 2. Agent extracts the hx-post target directly from the HTML input element
POST_PATH=$(echo "$HTML" | sed -n 's/.*hx-post="\([^"]*\)".*/\1/p' | head -n 1)

# 3. Agent posts a value and receives the updated plain HTML in 1 round-trip
UPDATED=$(curl -sS -b "$COOKIE_JAR" -c "$COOKIE_JAR" \
  -X POST --data-urlencode "new_value=Agent42" \
  "http://127.0.0.1:9000${POST_PATH}")

echo "$UPDATED" | grep -q "Hello, <strong>Agent42</strong>!"
rm -f "$COOKIE_JAR"
```

---

## Current Test Suite Gaps & Known Bugs to Address During Migration

1. **`tests/2_components_test.py` (`test_nav_is_visible_to_the_user`)**: Currently `xfail` due to broken `hyperscript` relocation → **fixed by Milestone 2/3**.
2. **`tests/2_components_test.py` (`test_multiselect_submit_round_trips_selection`)**: Currently `xfail` because `multiselect` checkboxes use per-option `name` attrs while `views.py` only reads `request.POST["new_value"]` → **fix in Milestone 2/3**.
3. **`tests/1_basic_test.py`**: Uses fixed `sleep(2)` / `sleep(10)` and body-wide substring asserts; migrate to Playwright auto-retrying `expect(...)` scoped to `#hs-content` / `#hs-nav` (matching `2_components_test.py`).
4. **`tests/conftest.py`**: Currently starts the port-9000 subprocess for *every* pytest invocation (even pure unit tests). Convert to a scoped fixture (`live_server`) so unit & Django `Client` tests run without starting a server.
5. **Security/hygiene edge case on `file_upload`**: `views.py` currently does `Path("tmp") / uploaded_file.name` without stripping directory components (`Path(uploaded_file.name).name`)—harden and cover in `T-COMP-11`.
6. **Debug leak in `styling_components.py:188`**: `set_primary_color` calls `self.text("Test")`—clean up and cover in `T-COMP-12`.
