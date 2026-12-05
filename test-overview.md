# Test Overview (`test-overview.md`)

Testing strategy, test matrix, and specific edge cases for HStream's architecture ([`architecture.md`](./architecture.md)).

Because HStream serves **both humans in browsers (htmx 4)** and **LLM agents / plain HTTP clients**, the test suite is deliberately layered across **4 strategies** instead of pushing everything through slow Playwright tests.

---

## Test Strategies (4 Layers)

| Layer | Tooling | Speed | What It Proves | What It Does *Not* Prove |
| :--- | :--- | :--- | :--- | :--- |
| **1. Unit** | `pytest` (pure Python, no Django/server) | ~ms | `RenderTree`, `Slot`, `TagNode`, `SlotHandle`, `ContextVar` isolation, structural path IDs, duplicate-key errors, component HTML escaping & formatting functions, custom `@component`. | HTTP routing, state tokens, htmx DOM morphing. |
| **2. In-Process HTTP** | `pytest` + Django `Client` (no subprocess, no browser) | ~10ms/test | Exact HTTP contract (`GET /`, `POST /set_component_value`), session persistence & reset, multipart file uploads, error cards, concurrent sessions, and **LLM-agent plain-HTML round-trips**. | Real browser JS/htmx 4 behavior, focus/caret, CSS visibility, CLI startup. |
| **3. Live HTTP / `curl`** | `urllib` (no cookies) against a real `hstream run` process | ~1–2s | End-to-end CLI startup (`hstream run`, `PORT`, paths with spaces), real `hs_state` round-trips with no cookies, plain-HTML self-describing agent workflow with **zero JavaScript**. | Browser DOM morphing, focus preservation, visual layout. |
| **4. Browser E2E** | `pytest` + Playwright Chromium against real server | ~2–5s/test | Real htmx 4 `innerMorph` behavior, focus & caret preservation, Enter-key submit blocking, `#spinner` indicator, in-flight input locking, nav visibility, file picker, matplotlib PNG rendering, zero JS errors. | Fast granular unit edge cases (too slow to duplicate here). |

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

### B. Nav Bar

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-NAV-01` | `hs.nav(...)` renders visibly where it is called | HTTP, Playwright | `#hs-content nav li a` has expected items in script order and is **visible**; there is no `#hs-nav` region and **no** `hyperscript` script tag is loaded. |
| `T-NAV-02` | Clicking nav item switches page & persists selection | HTTP, Playwright | Clicking `"About"` posts `new_value=About` and renders `"PAGE=About"` in `#hs-content` while the nav stays visible. |
| `T-NAV-03` | `with hs.nav_bar:` renders where called | Unit, Playwright | Content inside `with hs.nav_bar:` lands in a `<nav class="hs-nav-bar">` at that position in script order. |
| `T-NAV-04` | `with header.nav_bar:` on a placeholder | Unit, Playwright | A nav bar written to a placeholder at the *end* of the script renders where the placeholder was reserved, replaces earlier content, and updates when the selection changes. |
| `T-NAV-05` | Stale nav clears when omitted on rerun | HTTP, Playwright | Page 1 renders `hs.nav`; interaction switches to state without nav → no `<nav>` remains after `innerMorph` (no ghost nav items). |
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
| `T-COMP-08` | `button` one-shot semantics | HTTP, Playwright | Returns `False` on initial load; `True` on the click POST; `False` on every run another component triggered (the run's trigger key, not a stored flag, decides), so typing in a text box doesn't re-trigger it. |
| `T-COMP-09` | `pyplot` PNG data URI & non-empty image | HTTP, Playwright | `<img src="data:image/png;base64,...">` decodes to valid PNG (`\x89PNG`), `len > 1000`, height attribute set. |
| `T-COMP-10` | `write_dataframe` table structure & striped flag | Unit, Playwright | Renders `<table>` with exact headers & cell values; empty DataFrame renders without error; `striped=True` applies class properly. |
| `T-COMP-11` | `file_upload` upload, path return, Remove button | HTTP, Playwright | `multipart/form-data` upload stores the file in a per-session folder under `./tmp/`, returns its path (readable with `open()`), swaps input for `Current file: <name>` + `Remove` button; clicking `Remove` returns `None` and restores `<input type="file">`. Edge cases: filename with spaces; path traversal attempt (`../../evil.txt`) is sanitized to basename; a forged value (`secret.txt`, `../x`, another session's file) returns `None`; two sessions uploading `data.csv` don't overwrite each other. |
| `T-COMP-12` | `set_primary_color` styling override | Unit, Playwright | Emits valid `<style>` block with `--pico-...` CSS variable for light/dark theme; does not leak `"Test"` debug text. |
| `T-COMP-13` | Custom `@component` decorator | Unit, HTTP | Custom `@component` works on both `hs.my_comp(...)` and `p.my_comp(...)` (`SlotHandle`), receives auto-generated key and session value, and returns formatted value. |

### D. Pure Synchronous HTTP & LLM-Agent Interop (No Browser)

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-HTTP-01` | `GET /` returns full rendered HTML immediately | HTTP, `curl` | Status `200`, contains `<!DOCTYPE html>`, `#hs-content`, and the script's rendered text—**without** executing any JavaScript or calling a second endpoint. |
| `T-HTTP-02` | `POST /set_component_value` returns updated HTML in 1 hop | HTTP, `curl` | Single `POST` with the page's `hs_state` returns `200` with updated `#hs-content` HTML reflecting the new value immediately. |
| `T-HTTP-03` | End-to-end LLM-agent workflow (HTML discovery → POST → HTML read) | HTTP, `curl` | Agent fetches `GET /`, keeps the hidden `hs_state` field, parses `hx-post="/set_component_value?component_id=..."` directly from `<input>`/`<button>` markup (no hardcoded keys!), `POST`s input, reads plain semantic HTML output back, clicks nav to change page, reads new page HTML. |
| `T-HTTP-04` | Session reset on fresh `GET /` | HTTP, `curl` | After `POST` sets `name="Alice"`, a fresh `GET /` resets session back to default state (matching browser refresh expectations). |
| `T-HTTP-05` | Missing / unknown `component_id` on `POST` | HTTP | `POST /set_component_value` without `component_id` returns a clean `400` (or safe fallback) instead of a 500 traceback. |
| `T-HTTP-06` | `GET /run_hs` & `/partial_or_full_html_content` removed | HTTP | Confirm obsolete polling endpoints return `404` once deleted. |
| `T-HTTP-08` | State travels in the page, not a cookie | HTTP, `curl` | Two tabs (two `hs_state` streams) keep separate values; responses set no cookie; a client without cookies keeps state by posting `hs_state` back; an edited token gets `400`. |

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
| `T-UI-05` | In-flight locking prevents double-submit | Playwright | During a slow `0.8s` button handler, the button that posted is `disabled` while its POST is in flight and re-enabled once settled; a double-click sends one POST. Other inputs stay enabled and their requests queue behind it (`hx-sync` on `#hs-app`), so typing then clicking a button posts both. |
| `T-UI-06` | Zero JS console errors & no 404 asset requests | Playwright | Attach `page.on("pageerror")` and `page.on("response")` listeners across E2E tests to catch broken CDN URLs, missing htmx 4 attrs, or JS exceptions automatically. |
| `T-UI-07` | Browser reload (`page.reload()`) resets session cleanly | Playwright | Enter value, confirm rendered, `page.reload()`, confirm app returns to default value. |
| `T-UI-08` | A queued request carries the newest state | Playwright | Blur a slow input, then another while the first is in flight: both values land (the token is added as the request leaves the queue). |
| `T-UI-09` | Tabs in one browser don't share state | Playwright | Tab 2 opening the app doesn't clear tab 1; tab 2 starts empty. |

### G. CLI & Packaging

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-CLI-01` | Script path containing spaces (`demo/file upload.py`) | Live HTTP / `curl` | `hstream run "demo/file upload.py"` starts and serves `200 OK`. |
| `T-CLI-02` | Custom `PORT` environment variable | Live HTTP / `curl` | `PORT=9123 hstream run ...` binds `0.0.0.0:9123` and serves `200 OK`. |
| `T-CLI-03` | `hstream deploy` Dockerfile generation & overwrite guard | Unit (`click.testing.CliRunner`) | Generates valid `Dockerfile` in `tmp_path`; refuses to overwrite existing `Dockerfile` with non-zero/error message. |
| `T-CLI-04` | `eject` command is removed | Unit (`CliRunner`) | `hstream eject` fails as unknown command (`exit_code != 0`). |

### H. Browser build (`hstream build`, Pyodide)

| ID | Test Case | Strategy | Specific Edge Cases / Assertions |
| :--- | :--- | :--- | :--- |
| `T-BROWSER-01` | Runtime renders and reads its dict session | Unit | Same `#hs-content` HTML as the server; stored values are read on rerun; buttons are one-shot. |
| `T-BROWSER-02` | Reruns are identical; keys are structural | Unit | Two runs give identical HTML (no ghost elements); keys are `hs_main_0`, `hs_main_1`. |
| `T-BROWSER-03` | Errors keep partial output, escaped | Unit | `hs-error` card with the exception and line number after the content rendered before the crash. |
| `T-BROWSER-04` | Multiselect list and upload round-trip | Unit | A list value reaches `multiselect`; `save_upload("../../evil.txt")` lands in `tmp/<session folder>/evil.txt` and `file_upload` returns it. |
| `T-BROWSER-05` | Static build output and Django-free runtime | Unit | `index.html` is the shared shell with `#hs-app` and Pyodide loaded first; the zip has `runner.py`, templates and vendored `yattag`, no `django_server`; `hstream.browser.runtime` imports with Django blocked. |
| `T-BROWSER-06` | Built site runs in Chromium and morphs | Playwright | Pyodide boots, nav bar renders, typing/clicking/multiselect rerun in the page, the input node survives the morph, no request reaches the network for hstream routes, no JS errors. |

### I. State and caching (`hs.state`, `hs.cache`)

| ID | Behavior | Layer | Assertion |
| :--- | :--- | :--- | :--- |
| `T-STATE-01` | `hs.cache` returns the stored result for the same arguments | Unit | Same args call the function once; different args or kwargs call it again. |
| `T-STATE-02` | The cache survives the script redefining the function | Unit | Two definitions of the same source share results; changed source, exceptions, `ttl`, `max_entries`, `clear()` and unpicklable args behave as documented. |
| `T-STATE-03` | `hs.state` is a session dict apart from component values | Unit | Values persist between runs under `hs_state:` keys; attribute and dict access; non-JSON values raise `TypeError`. |
| `T-STATE-04` | State survives POSTs, resets on `GET /` | HTTP | In-place `append` is saved across POSTs; a fresh `GET /` starts empty. |
| `T-STATE-05` | Cache spans reruns and sessions | HTTP | A second visitor gets the result computed for the first; a new argument computes once. |

---

## Example `curl` Agent Interop Test (`T-HTTP-03`)

This is the exact plain-HTTP workflow HStream guarantees for LLM agents—no browser, no JS, no extra API wrapper:

```bash
# 1. Agent fetches initial page (plain semantic HTML + signed state field)
HTML=$(curl -sS http://127.0.0.1:9000/)
echo "$HTML" | grep -q "What's your name?"
STATE=$(echo "$HTML" | sed -n 's/.*name="hs_state" value="\([^"]*\)".*/\1/p')

# 2. Agent extracts the hx-post target directly from the HTML input element
POST_PATH=$(echo "$HTML" | sed -n 's/.*hx-post="\([^"]*\)".*/\1/p' | head -n 1)

# 3. Agent posts a value and receives the updated plain HTML in 1 round-trip
UPDATED=$(curl -sS -X POST --data-urlencode "new_value=Agent42" \
  --data-urlencode "hs_state=$STATE" \
  "http://127.0.0.1:9000${POST_PATH}")

echo "$UPDATED" | grep -q "Hello, <strong>Agent42</strong>!"
```

---

## Component packages

`tests/unit/test_plugins.py` covers the plugin API (namespaces, entry-point
loading, `tag=` containers, page assets). `hstream-webawesome/tests` has its
own unit, HTTP and Playwright tests (`pytest hstream-webawesome/tests -c
hstream-webawesome/pyproject.toml`; the browser test needs the Web Awesome
CDN and is marked `e2e`).

---

## Running the Suite

| Command | Runs | Time |
| :--- | :--- | :--- |
| `uv run pytest -m "not e2e"` | Unit + in-process HTTP (no server, no browser) | ~2s |
| `uv run pytest -m e2e` | Live HTTP + Playwright (starts `hstream run` on port 9000) | ~30s |
| `uv run pytest` | Everything, fast layers first | ~35s |

Layers are marked by directory in `tests/conftest.py`: `tests/unit` (`unit`),
`tests/http_client` (`http`), `tests/live` (`live` + `e2e`), `tests/e2e`
(`e2e`), and run in that order so a broken build fails fast. Playwright needs
`uv run playwright install chromium` once. CI runs the fast layers as a gate, then the E2E layers.

Every Playwright test fails if the page logged a JS exception or any response
was `>= 400` (the `render` fixture in `tests/e2e/conftest.py`), which covers
`T-UI-06` across the whole E2E suite.

---

## Coverage Map

Where each test ID is implemented (all passing).

| ID | Unit (`tests/unit`) | HTTP (`tests/http_client/test_http.py`) | Live (`tests/live`) | Playwright (`tests/e2e`) |
| :--- | :--- | :--- | :--- | :--- |
| `T-TREE-01` | `test_placeholder_overwrite_replaces_content` | `test_placeholder_over_http` | | `test_ui.py::test_placeholder_overwrite_and_out_of_order` |
| `T-TREE-02` | `test_repeated_overwrites_keep_a_stable_id` | | | |
| `T-TREE-03` | `test_out_of_order_fill` | `test_placeholder_over_http` | | `test_ui.py::test_placeholder_overwrite_and_out_of_order` |
| `T-TREE-04` | `test_with_placeholder_holds_several_items_and_replaces_them` | | | `test_ui.py::test_placeholder_with_block_clear_and_section` |
| `T-TREE-05` | `test_clear_empties_then_refills` | | | `test_ui.py::test_placeholder_with_block_clear_and_section` |
| `T-TREE-06` | `test_empty_placeholder_renders_an_empty_div` | `test_placeholder_over_http` | | |
| `T-TREE-07` | `test_placeholder_inside_html_tag_stays_inside` | | | `test_ui.py::test_placeholder_with_block_clear_and_section` |
| `T-TREE-08` | `test_nested_placeholders` | | | |
| `T-TREE-09` | `test_structural_ids_in_loops`, `test_structural_ids_are_deterministic_across_runs` | `test_loop_inputs_round_trip_independently` | | |
| `T-TREE-10` | `test_duplicate_explicit_key_renders_error_card`, `test_overwriting_a_placeholder_is_not_a_duplicate` | `test_duplicate_key_over_http` | | |
| `T-TREE-11` | | `test_explicit_key_survives_conditional_shift` | | `test_ui.py::test_explicit_key_survives_conditional_shift` |
| `T-NAV-01` | `test_nav_renders_inline_where_called` | `test_nav_clicks_and_stale_nav_clears` | | `test_components.py::test_nav_is_visible_to_the_user`, `test_nav_renders_items` |
| `T-NAV-02` | `test_nav_returns_and_marks_the_selected_item` | `test_nav_clicks_and_stale_nav_clears`, `test_agent_discovers_actions_from_html` | `test_agent_workflow_over_real_http` | `test_components.py::test_nav_click_switches_page` |
| `T-NAV-03` | `test_nav_bar_renders_where_called` | | | |
| `T-NAV-04` | `test_nav_bar_on_a_placeholder_renders_there`, `test_out_of_order_header_via_placeholder` | | | `test_ui.py::test_nav_function_items_and_header_placeholder` |
| `T-NAV-05` | `test_no_nav_when_not_called` | `test_nav_clicks_and_stale_nav_clears` | | `test_ui.py::test_stale_nav_clears` |
| `T-NAV-06` | `test_nav_with_function_items` | | | `test_ui.py::test_nav_function_items_and_header_placeholder` |
| `T-COMP-01` | `test_markdown_renders_html_and_non_strings` | | | `test_basic.py::test_markdown` |
| `T-COMP-02` | `test_text_input_escapes_value`, `test_text_input_cleared_value_does_not_revert_to_default` | `test_text_input_escaping_and_clearing` | | `test_basic.py::test_text` |
| `T-COMP-03` | `test_number_input_parsing`, `test_number_input_zero_default_is_kept` | `test_number_input_zero_and_negative` | | `test_basic.py::test_number_input` |
| `T-COMP-04` | `test_select_box_marks_selected_and_returns_option` | `test_select_box_persists_across_other_widgets` | | `test_basic.py::test_select_box` |
| `T-COMP-05` | `test_multiselect_values` | `test_multiselect_submit_and_uncheck_all` | | `test_components.py::test_multiselect_submit_round_trips_selection` |
| `T-COMP-06` | `test_slider_defaults_to_min_and_parses` | `test_slider_update` | | `test_basic.py::test_slider` |
| `T-COMP-07` | `test_checkbox_returns_bool_and_posts_the_toggled_value` | `test_checkbox_toggle` | | `test_basic.py::test_checkbox_toggles` |
| `T-COMP-08` | `test_button_is_one_shot` | `test_button_one_shot_over_http` | | `test_basic.py::test_button` |
| `T-COMP-09` | `test_pyplot_png` | | | `test_components.py::test_pyplot_renders_png_data_uri` |
| `T-COMP-10` | `test_write_dataframe` | | | `test_components.py::test_write_dataframe_renders_table` |
| `T-COMP-11` | `test_file_upload_states`, `test_file_upload_rejects_paths_outside_its_folder` | `test_file_upload_round_trip_and_remove`, `test_file_upload_path_traversal_is_sanitized`, `test_file_upload_value_cannot_be_forged`, `test_uploads_are_separated_per_session` | | `test_components.py::test_file_upload_round_trips_filename_and_remove` |
| `T-COMP-12` | `test_set_primary_color` | | | |
| `T-COMP-13` | `test_custom_component_on_hs_and_placeholder` | `test_custom_component_over_http` | | |
| `T-HTTP-01` | | `test_get_returns_full_rendered_page` | `test_agent_workflow_over_real_http` | |
| `T-HTTP-02` | | `test_post_returns_updated_fragment_in_one_hop` | `test_agent_workflow_over_real_http` | |
| `T-HTTP-03` | | `test_agent_discovers_actions_from_html` | `test_agent_workflow_over_real_http` | |
| `T-HTTP-04` | | `test_fresh_get_resets_session` | | `test_ui.py::test_reload_resets_session` |
| `T-HTTP-05` | | `test_missing_component_id_is_400`, `test_unknown_component_id_is_harmless` | | |
| `T-HTTP-06` | | `test_polling_endpoints_are_gone`, `test_wrong_methods_are_rejected` | | |
| `T-HTTP-08` | | `test_tabs_keep_separate_state`, `test_state_needs_no_cookie`, `test_tampered_state_is_rejected` | `test_agent_workflow_over_real_http` | |
| `T-CONC-01` | `test_context_is_isolated_between_threads` | `test_concurrent_sessions_are_isolated` | `test_concurrent_agents_over_real_http` | |
| `T-CONC-02` | `test_context_is_reset_after_exception` | `test_exception_renders_error_card_after_earlier_output` | | |
| `T-CONC-03` | | `test_syntax_error_renders_error_card`, `test_script_without_hs_import_errors_cleanly` | | |
| `T-CONC-04` | | `test_empty_script` | | |
| `T-CONC-05` | | `test_helper_module_writes_into_the_active_request` | | |
| `T-UI-01` | | | | `test_ui.py::test_focused_input_keeps_focus_and_caret` |
| `T-UI-02` | | | | `test_ui.py::test_typed_value_survives_clicking_a_button` |
| `T-UI-03` | | | | `test_ui.py::test_enter_does_not_reload_the_page` |
| `T-UI-04` | | | | `test_ui.py::test_spinner_shows_while_in_flight` |
| `T-UI-05` | | | | `test_ui.py::test_in_flight_button_is_locked`, `test_double_click_submits_once` |
| `T-UI-06` | | | | every test (`render` fixture) |
| `T-UI-07` | | | | `test_ui.py::test_reload_resets_session` |
| `T-UI-08` | | | | `test_ui.py::test_queued_request_carries_the_newest_state` |
| `T-UI-09` | | | | `test_ui.py::test_tabs_do_not_share_state` |
| `T-CLI-01` | | | `test_script_path_with_spaces_and_custom_port` | |
| `T-CLI-02` | | | `test_script_path_with_spaces_and_custom_port` | |
| `T-CLI-03` | `test_cli.py::test_deploy_writes_dockerfile`, `test_deploy_refuses_to_overwrite`, `test_deploy_quotes_paths_with_spaces` | | | |
| `T-CLI-04` | `test_cli.py::test_eject_is_not_a_command` | | | |
| `T-BROWSER-01` | `test_browser.py::test_run_script_renders_and_reads_session` | | | |
| `T-STATE-01`–`03` | `test_state.py` | | | |
| `T-STATE-04`, `05` | | `test_state_survives_posts_and_resets_on_get`, `test_cache_spans_reruns_and_sessions` | | |
| `T-BROWSER-02` | `test_browser.py::test_reruns_are_identical_and_keys_are_structural` | | | |
| `T-BROWSER-03` | `test_browser.py::test_errors_keep_partial_output_and_are_escaped` | | | |
| `T-BROWSER-04` | `test_browser.py::test_multiselect_list_and_upload_round_trip` | | | |
| `T-BROWSER-05` | `test_browser.py::test_build_writes_static_site`, `test_runtime_imports_without_django` | | | |
| `T-BROWSER-06` | | | | `test_browser_build.py::test_browser_build_runs_and_morphs` |

Also covered beyond the matrix: `hstream init` copies the packaged example,
every public `hs` method is documented in `docs/features/components.md`,
`hs` used outside a run raises a clear error,
positional `default_value` is honoured, `hs.html`/`hs.grid` attributes, the
yattag-compatible `hs.doc` API, and wrong HTTP methods return `405`.

---

## Bugs Found and Fixed During the Migration

1. **`test_nav_is_visible_to_the_user`** (was `xfail`): `hs.nav` now renders a plain visible `<nav>`; hyperscript is gone. The test passes without the mark.
2. **`test_multiselect_submit_round_trips_selection`** (was `xfail`): checkboxes are named `new_value` and the form carries `hs_multiple`, so the view stores the checked list (`[]` when none). The test passes without the mark and now also checks unchecking all.
3. **Fixed sleeps / body-wide asserts** in the old `tests/1_basic_test.py`: replaced by `tests/e2e/test_basic.py` with auto-retrying `expect(...)` scoped to `#hs-content` / `#hs-nav`.
4. **Session-wide server for every run**: replaced by the session-scoped `live_server` fixture, used only by `tests/live` and `tests/e2e`.
5. **Upload path traversal**: uploads are saved under their basename only, in a per-session folder, and `file_upload` only returns files from that folder.
6. **`set_primary_color` leaked `"Test"`** and produced a broken selector for `for_theme="dark"`: both fixed.
7. **`hstream deploy app.py` was broken**: `@click.argument("file", default=False)` made click parse the filename as a boolean. Found by `T-CLI-03`; the overwrite guard now also exits non-zero.
8. **Components ignored positional / signature defaults**: e.g. `hs.number_input("N")` rendered `value="None"`. The wrapper now binds the call's arguments.
9. **`text_input` returned `"None"`** when a POST carried no value, and `number_input`/`slider` returned strings after the first interaction: they now return `""` and numbers respectively.
