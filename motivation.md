# Why HStream Exists

HStream exists to let **humans and LLM agents** turn plain Python scripts into interactive web apps in minutes—built on boring, standard web primitives (Django, htmx, semantic HTML, and classless CSS) so they are simple to customize, simple to talk to over HTTP, and easy to deploy anywhere Django can deploy.

---

## The Problem

Linear script-to-app tools like Streamlit nailed day-1 developer experience: write Python top to bottom, bind an input to a variable, render a dataframe or plot, and you have a working app.

Where existing tools get in the way:

- **Opaque frontend runtimes.** Heavy JS bundles, custom WebSocket protocols, and framework-specific widget trees make styling, debugging, and custom HTML awkward.
- **Deployment and dependency bloat.** Shipping a small Python UI often pulls in complex server/frontend machinery instead of behaving like a standard Python web app.
- **Poor fit for agent-to-agent workflows.** A JS-hydrated React app is a bad interface when one LLM agent wants to build a quick tool and another agent wants to call it without spinning up a headless browser.

---

## The Bet: Script Ergonomics on Standard Web Primitives

HStream keeps the **linear Python script model** for day-1 speed, backed by a **minimal, traditional web stack**:

```python
from hstream import hs

name = hs.text_input("What's your name?")
hs.markdown(f"Hello, **{name}**!")
```

Underneath that script API:

- **Django** handles routing, sessions, and the HTTP request/response lifecycle—so HStream deploys anywhere Django can deploy (a single container, Railway, Fly, Render, a VM, etc.) with no exotic runtime requirements.
- **htmx (v4 `innerMorph`)** handles interactivity over plain HTTP—no custom WebSocket state engine, no Node/JS build step, no bundled SPA runtime.
- **Semantic HTML (`yattag`) + classless CSS (`Pico`)** produce clean, readable markup that looks good out of the box and can be customized directly inline (`with hs.html("section"):`, swappable stylesheets, CSS variables, or custom `@component` helpers).
- **Minimal dependencies.** Core runtime dependencies are just `django`, `yattag`, `markdown`, `beautifulsoup4`, and `click`.

---

## Built for LLM Agents Too (Simple APIs, Plain HTML, No Fluff)

Standard hypermedia isn't just cleaner for humans—it is a natural fit for **LLM agents building and calling tools for each other**.

### 1. Low-friction for an agent to build
When an LLM agent needs to spin up an interactive tool or UI, a React/SPA stack creates massive incidental complexity: `package.json`, bundlers, client state stores, CORS, and separate API serialization layers.

With HStream, an agent writes **one linear Python file** with no build step and minimal dependencies. It can write, run, test, and iterate in a tight loop.

### 2. Simple for another agent to call—plain HTML, not a React app
Because an HStream app renders **plain, semantic HTML over simple HTTP endpoints** rather than shipping an empty `<div>` hydrated by JavaScript:

- **Agent A** can build an interactive tool in a handful of Python lines.
- **Agent B** can talk to that tool directly over HTTP—no headless browser, no JS execution, no DOM-hydration wait, and no extra API wrapper just to make the app machine-readable.
- A `GET` returns clean, readable HTML describing both the current state and the available actions (`<input>`, `<select>`, `<button>`, and their `hx-post` targets like `/set_component_value?component_id=...`). A `POST` updates state and returns updated plain HTML.

In other words, **the same simple hypermedia surface works for both a human in a browser and another agent over HTTP**. No fluff.

---

## Design Principles

These principles guide what belongs in HStream (and what doesn't):

1. **Linear script first.** App code should read like a simple top-to-bottom Python script with zero frontend boilerplate.
2. **Plain HTML and HTTP over custom runtimes.** Prefer native HTML elements, standard HTTP requests, and htmx morphing over custom JavaScript frameworks or proprietary protocols.
3. **Easy to deploy anywhere Django runs.** Stay a lightweight, standard Django-backed Python package with minimal dependencies and straightforward container/PaaS deployment.
4. **Stay lean—no ejectability complexity.** HStream does *not* try to scaffold or maintain an ejectable Django codebase. Keeping HStream focused on running HStream scripts avoids carrying extra abstraction and maintenance complexity for code generation/ejection.
5. **Direct HTML/CSS escape hatches.** Never trap users behind opaque widgets—inline `hs.html(...)`, CSS theming, and `@component` give direct control over the rendered HTML.

---

## Where HStream Sits

| Approach | Day-1 speed | Custom HTML/CSS | Agent-to-agent over plain HTTP | Dependencies & deployment |
| :--- | :--- | :--- | :--- | :--- |
| **Streamlit** | Very fast | Awkward / constrained | Heavy (JS/WebSocket frontend) | Custom runtime & heavier deps |
| **React / SPA + API** | Slow (boilerplate & build step) | Full control | Requires headless browser or separate API | Node toolchain + backend deploy |
| **Raw Django + htmx** | Moderate (routes, views, templates) | Full control | Plain HTML over HTTP | Standard Django deploy |
| **HStream** | Very fast (single Python script) | Inline semantic HTML & CSS | Plain HTML over HTTP | Minimal deps; deploys anywhere Django runs |

---

## Trade-offs & Non-Goals

Being explicit about what HStream is *not* trying to be keeps the project focused:

- **Not a React/SPA competitor.** If an app needs rich offline/client-side state, complex drag-and-drop canvases, or frame-by-frame client animations, a JS frontend framework is the right tool.
- **Not a massive JS widget marketplace.** HStream favors native semantic HTML elements and lightweight Python helpers over wrapping hundreds of heavyweight frontend libraries.
- **Not a Django project generator / ejectable scaffold.** If you already know you're building a large multi-app Django product with bespoke auth, ORM models, and complex routing, start directly in Django rather than expecting HStream to eject into one.
