# Run in the browser (no server)

`hstream build` turns a script into a static site where your Python runs in
the visitor's browser via [Pyodide](https://pyodide.org). There's no Django
and no server: host the output on GitHub Pages, S3, Netlify, or open it from
any static file server.

```
hstream build example.py            # writes dist/
hstream build example.py --serve    # build, then serve on http://127.0.0.1:8000 with live reload
hstream build app.py -r humanize    # extra PyPI packages for micropip
hstream build example.py --static   # one self-contained example.html
hstream build example.py --static -o page.html
hstream build example.py --static --clipboard   # copy the HTML instead of writing it
```

`--serve` live-reloads: it serves `app.py` from your source file (not the copy
in `dist/`) and adds a small poller to the page, only while serving. When the
file changes, the page fetches the new script and reruns it in the running
Pyodide, with no page reload, and component values are kept. A change to
`requirements.txt` needs a restart of `--serve`. `dist/` itself has no
live-reload code, so it stays ready to deploy.

`--static` inlines `hstream_browser.js` and embeds the script and
`hstream.zip` as base64 `data:` URLs in `HSTREAM_CONFIG`, so the page needs no
files next to it and works from `file://`. Pyodide still loads from its CDN.
`--clipboard` uses `pbcopy`, `clip`, or `wl-copy`/`xclip`/`xsel`.

Packages Pyodide ships with (numpy, pandas, matplotlib, ...) are loaded
automatically from your script's imports. Other pure-Python packages on PyPI
are installed by micropip from:

- a `requirements.txt` next to your script, used automatically, or
- `-r`, which takes a package name (`-r humanize`) or a requirements file
  (`-r browser.txt`, which replaces the automatic `requirements.txt`).

Comments, pip options (`-e`, `--index-url`, ...) and hstream's own
dependencies (django, yattag, click, markdown) are skipped. Pins must match a
version micropip can find: a pin on a package Pyodide ships (say
`numpy==1.26.0`) fails if Pyodide has a different version.

## How it works

The server version and the browser version share every component, and the
components emit exactly the same markup (`hx-post="/set_component_value?..."`).
Only the transport changes:

| | Django (`hstream run`) | Browser (`hstream build`) |
| --- | --- | --- |
| Runs the script | `execute_user_script` in a Django view | the same `execute_user_script`, in Pyodide |
| Component state | signed `hs_state` token in the page | a dict in `hstream/browser/runtime.py` |
| Gets HTML to the DOM | HTTP response, htmx `innerMorph` | synthetic `Response`, htmx `innerMorph` |

`hstream_browser.js` listens for htmx's `htmx:before:request` event and, for
hstream's own routes, replaces `ctx.fetch` with a function that calls into
Python. That function answers with a `Response` whose body is the new HTML and
whose `HX-Retarget: #hs-app` / `HX-Reswap: innerMorph` headers tell htmx
where to morph it. htmx itself is unmodified - it still collects form values,
`hx-vals` and files, and does the morph, focus and input-state preservation.

Output layout:

```
dist/
  index.html          the same page shell `hstream run` serves, plus pyodide
  hstream_browser.js  boots Pyodide and stands in for the Django views
  hstream.zip         the hstream package (minus Django) plus vendored yattag
  app.py              your script
```

## Component packages

Installed component packages (`hstream.components` entry points, such as
`hstream[webawesome]`'s `hs.wa`) are bundled into `hstream.zip` with a
`bundled_plugins.json` list, and imported when the runtime starts, so they
work in the browser too.

## Differences from the server

- First load downloads Pyodide (~10MB, cached by the browser afterwards), so
  the first render takes a few seconds.
- The script runs on the page's main thread, so the page doesn't respond while
  a long script runs.
- Your code and any data it reads are public: they're downloaded by every
  visitor. Don't put secrets in a browser build.
- `file_upload` stores files in Pyodide's in-memory filesystem under
  `tmp/<session folder>/`, the same layout the server uses, and returns the
  path, so `open(path)` works unchanged.
- Network calls from your script go through the browser, so they're subject to
  CORS.
