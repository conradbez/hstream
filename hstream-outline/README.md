# hstream-outline

A Workflowy-style outliner for [HStream](../README.md): `hs.outline`.
Ported from dot-dash's `BulletRow` as a [Lit](https://lit.dev) custom
element, `<hs-outline>`.

```python
from hstream import hs
from hstream_outline import walk

tree = hs.outline(
    ["Groceries", {"title": "Work", "children": ["Email Sam"]}], key="todo"
)
for depth, node in walk(tree):
    hs.markdown(f"{'  ' * depth}- {node['title']}")
```

Install: `pip install "hstream[outline]"` (or `hstream-outline`). Run the demo:
`hstream run hstream-outline/examples/outline_demo.py`.

## What it returns

A list of nodes, each:

```python
{
    "id": "...",
    "title": "...",
    "text": "markdown notes",
    "collapsed": False,
    "children": [...],
}
```

`default_value` accepts shorthand: a string is a title, a dict may leave out
any field. `normalize(value)` turns either into full nodes; `walk(nodes)`
yields `(depth, node)` top to bottom.

## Keys

| Key | In the title | In the notes |
| :--- | :--- | :--- |
| Enter | new bullet (at the start: room above; mid-line: split) | newline (in empty notes: new bullet) |
| Shift+Enter | go to the notes | newline |
| Mod+Enter | | new bullet |
| Esc | | back to the title |
| Tab / Shift+Tab | indent / outdent | same |
| Alt+Shift+↑/↓ | move the bullet | same |
| Mod+Shift+Enter | wrap in a new parent | same |
| ↑ / ↓ at the edge | previous / next line | same |
| Backspace | on an empty bullet: delete it | when empty: back to the title |

Notes are for paragraphs: while you edit them they open as a box at least
five lines tall, and blank lines between paragraphs are kept. Pasting several
lines into a title makes one bullet per line; deeper indentation nests.

## How it talks to the server

- The server renders `<hs-outline value="<json>" hx-post=… hx-trigger="hs-change">`.
  Inside it, a plain nested `<ul>` of the same tree, so `curl` and LLM agents
  can read it (hidden in the browser by the element's shadow root).
- The element posts the whole tree as `new_value` (JSON) 400 ms after an edit,
  and at once when focus leaves the outline. Typing never waits on the server.
- When the response morphs `value` back in, a value the element itself sent is
  ignored (you may have typed since); a different one replaces the tree, so a
  script can still set it.
- Agents: POST `new_value=<json list>` and `hs_state` to the `hx-post` URL.

## Building the JavaScript

`src/hstream_outline/hs-outline.js` is built and committed, so users need no
Node. Rebuild it after changing `frontend/src/`:

```sh
cd hstream-outline/frontend
npm install
npm run build      # typecheck + bundle into ../src/hstream_outline/hs-outline.js
npm run watch      # rebuild on save (reload the page to pick it up)
```

`build.mjs` bundles only this package's code (~15 KB). Lit and marked load
from pinned jsdelivr URLs, the versions in `frontend/node_modules`, as Pico
and htmx do. Files:

- `frontend/src/tree.ts`: the tree and its edits (indent, split, move, paste),
  pure functions ported from dot-dash's store.
- `frontend/src/hs-outline.ts`: the element: rendering, keys, focus, posting.

## Not ported (yet)

Drag-and-drop by the dot, multi-bullet selection, `@` mentions, run status
and attachments: they belong to dot-dash's prompt runner, not an outliner.
