"""A Workflowy-style outliner for HStream: ``hs.outline``.

::

    from hstream import hs

    tree = hs.outline(["Groceries", {"title": "Work", "children": ["Email Sam"]}])
    hs.markdown(f"{len(tree)} top-level bullets")

Each bullet has a one-line title and a markdown body. Enter makes a bullet,
Tab / Shift+Tab nest it, Alt+Shift+Up/Down move it. The outline returns the
tree as a list of dicts::

    {"id": "...", "title": "...", "text": "...", "collapsed": False, "children": [...]}

The browser side is the ``<hs-outline>`` custom element (Lit), built from
``frontend/`` into ``hs-outline.js``; it posts the whole tree as JSON a moment
after an edit and when focus leaves the outline. Inside the element the server
also renders the tree as a plain nested ``<ul>``, so an HTTP client can read
it; to change it, POST ``new_value=<json list>`` to the element's ``hx-post``.
"""

from __future__ import annotations

import json
from importlib.resources import files
from typing import Any, Iterable, List, Optional
from urllib.parse import quote

from hstream import component
from hstream.context import current_tree

__all__ = ["outline", "normalize", "walk"]

_JS = files("hstream_outline").joinpath("hs-outline.js").read_text()


def normalize(value: Any, _path: str = "n") -> List[dict]:
    """The tree as a list of complete node dicts.

    Accepts the posted JSON string, a list of nodes, or shorthand: a node can
    be a string (its title) or a dict with any of ``title``, ``text``,
    ``collapsed``, ``children`` and ``id``. Missing ids are derived from the
    node's position, so the same default gives the same ids on every run.
    """
    if isinstance(value, str):
        try:
            value = json.loads(value) if value.strip() else []
        except ValueError:
            value = []
    if value is None:
        value = []
    if isinstance(value, (str, dict)) or not isinstance(value, Iterable):
        value = [value]
    nodes = []
    for i, node in enumerate(value):
        if not isinstance(node, dict):
            node = {"title": "" if node is None else str(node)}
        path = f"{_path}{i}"
        nodes.append(
            {
                "id": str(node.get("id") or path),
                "title": str(node.get("title") or ""),
                "text": str(node.get("text") or ""),
                "collapsed": bool(node.get("collapsed", False)),
                "children": normalize(node.get("children") or [], f"{path}_"),
            }
        )
    return nodes


def walk(nodes: List[dict], depth: int = 0):
    """Yield ``(depth, node)`` for every node, top to bottom."""
    for node in nodes:
        yield depth, node
        yield from walk(node["children"], depth + 1)


def _fallback(tree, nodes: List[dict]) -> None:
    """The tree as a nested list: what non-browser clients read."""
    with tree.tag("ul"):
        for node in nodes:
            with tree.tag("li", ("data-id", node["id"])):
                with tree.tag("strong"):
                    tree.text(node["title"])
                if node["text"]:
                    with tree.tag("p"):
                        tree.text(node["text"])
                if node["children"]:
                    _fallback(tree, node["children"])


@component(tag="hs-outline")
def outline(
    self,
    default_value: Any = None,
    *,
    key: Optional[str] = None,
    placeholder: str = "Untitled",
    readonly: bool = False,
    **attrs: Any,
) -> List[dict]:
    """An outliner; returns its tree (see :func:`normalize` for the shape).

    ``default_value`` is the starting tree, until the user edits it.
    ``readonly=True`` shows it without editing.
    """
    tree = current_tree()
    tree.add_asset(f'<script type="module">{_JS}</script>')
    nodes = normalize(attrs.pop("value", None))
    url = f"/set_component_value?component_id={quote(str(key))}"
    pairs = [
        ("value", json.dumps(nodes, ensure_ascii=False, separators=(",", ":"))),
        ("placeholder", placeholder),
        ("hx-post", url),
        ("hx-trigger", "hs-change"),
        ("hx-vals", "js:{new_value: ctx.sourceEvent.detail}"),
    ]
    if readonly:
        pairs.append(("readonly", ""))
    pairs += [(k.replace("_", "-"), str(v)) for k, v in attrs.items() if v is not None]
    self.attr(*pairs)
    _fallback(tree, nodes)
    return normalize
