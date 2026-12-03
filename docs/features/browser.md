# Run in the browser (no server)

`hstream build` turns a script into a static site where your Python runs in
the visitor's browser via [Pyodide](https://pyodide.org). There's no Django
and no server: host the output on GitHub Pages, S3, Netlify, or open it from
any static file server.

```
hstream build example.py            # writes dist/
hstream build example.py --serve    # build, then serve on http://127.0.0.1:8000
hstream build app.py -r humanize    # extra PyPI packages for micropip
```

Packages Pyodide ships with (numpy, pandas, matplotlib, ...) are loaded
automatically from your script's imports. Use `-r` for other pure-Python
packages on PyPI.

## How it works

The server version and the browser version share every component, and the
components emit exactly the same markup (`hx-post="/set_component_value?..."`).
Only the transport changes:

| | Django (`hstream run`) | Browser (`hstream build`) |
| --- | --- | --- |
| Runs the script | `execute_user_script` in a Django view | the same `execute_user_script`, in Pyodide |
| Component state | signed-cookie session | a dict in `hstream/browser/runtime.py` |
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
