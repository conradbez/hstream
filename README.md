# HStream

Turn a Python script into an interactive web app:

```python
from hstream import hs

name = hs.text_input("What's your name?")
hs.markdown(f"Hello, **{name}**!")
```

Powered by [Django](https://github.com/django/django) + [htmx](https://github.com/bigskysoftware/htmx): plain HTML over HTTP, no JavaScript build step, deploys anywhere Django can, with four runtime dependencies. Inspired by [Streamlit](https://github.com/streamlit/streamlit).

## Usage

```bash
pip install hstream
hstream init            # writes example.py
hstream run example.py  # http://127.0.0.1:8000
```

![hstream demo](./demo/example.png)

## Features

- **Linear scripts.** Inputs return values; each interaction reruns the script top to bottom.
- **Components:** markdown, text/number inputs, sliders, select boxes, multiselects, checkboxes, buttons, file uploads, screenshots of the page or one element, matplotlib plots, pandas tables. [Full list](docs/features/components.md).
- **State and caching:** `hs.state` keeps per-session values between reruns; `@hs.cache` stores slow results across reruns and users.
- **Placeholders:** `p = hs.placeholder()` reserves a spot to fill or overwrite later in the script.
- **Navigation:** `page = hs.nav(["Home", "About"])` and `with hs.nav_bar:` render a nav bar where you call them (or in a placeholder: `with header.nav_bar:`).
- **Your own HTML:** `with hs.html("section"):`, Pico CSS theming, and `@component` for custom components.
- **Component packages:** other packages can add components to `hs` through an entry point. `pip install "hstream[webawesome]"` gives you all 78 [Web Awesome](https://webawesome.com) components (`from hstream import wa`, then `wa.input(...)`; [hstream-webawesome](hstream-webawesome/README.md)); `pip install "hstream[3d]"` adds clickable 3D viewers (`viewer3d.model_viewer`, `viewer3d.babylon`; [hstream-3d](hstream-3d/README.md)); [write your own](docs/features/components.md#components-from-other-packages-plugins).
- **Agent friendly:** `GET /` returns the rendered page, and each control's `hx-post` URL is in the HTML, so another program (or LLM agent) can drive the app with plain HTTP: no cookies, just post back the page's hidden `hs_state` field.
- **Easy deployment:** `hstream deploy app.py` writes a Dockerfile.
- **No server option:** `hstream build app.py --serve` builds a static site that runs in the browser with Pyodide ([details](docs/features/browser.md)).

## In the browser (Pyodide)

The same script also runs with no server: `hstream build` writes a static site
where [Pyodide](https://pyodide.org) runs your Python in the visitor's browser.

```bash
hstream build app.py          # writes dist/ (index.html, hstream_browser.js, hstream.zip, app.py)
hstream build app.py --serve  # build and serve on http://127.0.0.1:8000, live-reloading edits to app.py
hstream build app.py --static              # one self-contained app.html (-o name.html to rename)
hstream build app.py --static --clipboard  # copy that HTML to the clipboard instead
```

The `--static` file opens straight from disk (double-click it) and can be
emailed or pasted anywhere that takes HTML. Only Pyodide itself comes from its
CDN.

Host `dist/` on any static host (GitHub Pages, S3, Netlify), or put it in an
existing page with `<iframe src="dist/index.html"></iframe>`. hstream boots
Pyodide itself, so you don't need a PyScript `<script type="py">` tag (and
that route isn't supported). Pyodide's own packages (numpy, pandas,
matplotlib) load from your imports. Other PyPI packages come from a
`requirements.txt` next to your script (used automatically), or from
`-r humanize` / `-r other.txt`. See
[docs/features/browser.md](docs/features/browser.md).

See [motivation.md](./motivation.md) for the rationale and [architecture.md](./architecture.md) for how it works. More examples are in [demo/](./demo) (`hstream run demo/nav_bar.py` browses them).

![hstream demo](./demo/example_demo.gif)

## Technologies

Big thanks to Streamlit, htmx, Yattag, Pico CSS and Django.
