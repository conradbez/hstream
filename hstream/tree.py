"""Per-request render tree.

Every script run builds one ``RenderTree``. Components, ``hs.html(...)`` tags
and placeholders are nodes in it, so a placeholder reserved early in a script
can be filled later and still render where it was reserved.

IDs are structural: a child's path is its parent's path plus its index among
the parent's keyed children (``hs_main_0``, ``hs_main_2_0``), so
reruns of the same script produce the same IDs without inspecting the stack.
"""

import inspect
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Union

from yattag.simpledoc import _attributes, dict_to_attrs, html_escape

from hstream.template import error_card

VOID_ELEMENTS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "track",
    "wbr",
}


@dataclass
class HtmlLeaf:
    html: str


@dataclass
class TagNode:
    tag: str
    attrs: Dict[str, Any]
    path: str
    children: List["Node"] = field(default_factory=list)
    child_counter: int = 0
    # Set on the container that wraps a component, for duplicate-key tracking.
    key: Optional[str] = None


@dataclass
class Slot:
    id: str
    mode: Literal["append", "replace"]
    path: str
    children: List["Node"] = field(default_factory=list)
    child_counter: int = 0


Node = Union[HtmlLeaf, TagNode, Slot]
Parent = Union[TagNode, Slot]


class TagContext:
    """Returned by ``tree.tag(...)``: the node is attached on creation and
    becomes the insertion point while the ``with`` block is open."""

    def __init__(self, tree: "RenderTree", node: TagNode):
        self.tree = tree
        self.node = node

    def __enter__(self) -> TagNode:
        self.tree.push(self.node)
        return self.node

    def __exit__(self, *exc) -> None:
        self.tree.pop(self.node)


class RenderTree:
    def __init__(self) -> None:
        self.main = Slot(id="hs-content", mode="append", path="hs_main")
        self.active_stack: List[Parent] = [self.main]
        # Counter rather than set so a cleared placeholder can give its keys back.
        self.seen_keys: Counter = Counter()
        # Page assets (<link>/<script>) in first-use order; a dict dedupes.
        self.assets: Dict[str, None] = {}

    # -- insertion point -------------------------------------------------

    @property
    def active(self) -> Parent:
        return self.active_stack[-1]

    def push(self, node: Parent) -> None:
        self.active_stack.append(node)

    def pop(self, node: Parent) -> None:
        if self.active_stack[-1] is not node:
            raise RuntimeError("HStream render stack is out of order")
        self.active_stack.pop()

    def _next_path(self, parent: Parent) -> str:
        path = f"{parent.path}_{parent.child_counter}"
        parent.child_counter += 1
        return path

    # -- yattag-style builder API (used by components and `hs.html`) -----

    def tag(self, tag_name: str, *args, **kwargs) -> TagContext:
        parent = self.active
        node = TagNode(tag_name, _attributes(args, kwargs), self._next_path(parent))
        parent.children.append(node)
        return TagContext(self, node)

    def stag(self, tag_name: str, *args, **kwargs) -> None:
        """A tag with no children (``<input ... />``)."""
        with self.tag(tag_name, *args, **kwargs):
            pass

    def text(self, *strings) -> None:
        for s in strings:
            self.active.children.append(HtmlLeaf(html_escape(s)))

    def asis(self, *strings) -> None:
        for s in strings:
            self.active.children.append(HtmlLeaf(str(s)))

    def line(self, tag_name: str, text_content, *args, **kwargs) -> None:
        with self.tag(tag_name, *args, **kwargs):
            self.text(text_content)

    def attr(self, *args, **kwargs) -> None:
        node = self.active
        if not isinstance(node, TagNode):
            raise RuntimeError("attr() can only be used inside a tag")
        node.attrs.update(_attributes(args, kwargs))

    def add_error(self, html: str) -> None:
        """Error cards always go to the end of the main region."""
        self.main.children.append(HtmlLeaf(error_card(html)))

    # -- components and slots --------------------------------------------

    def add_asset(self, html: str) -> None:
        self.assets.setdefault(str(html), None)

    def open_component(self, key: Optional[str] = None, tag: str = "div") -> TagNode:
        """Attach a component container to the active node (not yet entered)."""
        parent = self.active
        path = self._next_path(parent)
        key = key or path
        node = TagNode(tag, {"id": f"container_for_{key}"}, key, key=key)
        parent.children.append(node)
        self.seen_keys[key] += 1
        return node

    def placeholder(self) -> Slot:
        parent = self.active
        path = self._next_path(parent)
        slot = Slot(id=path, mode="replace", path=path)
        parent.children.append(slot)
        return slot

    def clear(self, parent: Parent) -> None:
        self._release_keys(parent.children)
        parent.children = []
        # Replaced content reuses the same IDs, so innerMorph diffs it in place.
        parent.child_counter = 0

    def _release_keys(self, nodes: List[Node]) -> None:
        for node in nodes:
            if isinstance(node, TagNode) and node.key is not None:
                self.seen_keys[node.key] -= 1
            if isinstance(node, (TagNode, Slot)):
                self._release_keys(node.children)

    def duplicate_keys(self) -> List[str]:
        return [key for key, count in self.seen_keys.items() if count > 1]

    # -- serialisation ---------------------------------------------------

    def render(self) -> str:
        """The inner HTML of ``#hs-app``: the main region, then page assets."""
        main = self._render_children(self.main.children)
        duplicates = self.duplicate_keys()
        if duplicates:
            main += error_card(
                html_escape(
                    "Duplicate component keys: "
                    + ", ".join(sorted(duplicates))
                    + ". Give each component a unique key=..."
                )
            )
        # After <main>: a script asset then runs once the app's elements are
        # parsed, and a stylesheet doesn't hold up the first paint.
        assets = "".join(self.assets)
        return f'<main class="container" id="hs-content">{main}</main>{assets}'

    def _render_children(self, nodes: List[Node]) -> str:
        return "".join(self._render_node(node) for node in nodes)

    def _render_node(self, node: Node) -> str:
        if isinstance(node, HtmlLeaf):
            return node.html
        if isinstance(node, Slot):
            return f'<div id="{node.id}">{self._render_children(node.children)}</div>'
        attrs = dict_to_attrs({k: v for k, v in node.attrs.items() if v is not None})
        open_tag = f"<{node.tag} {attrs}" if attrs else f"<{node.tag}"
        if node.tag in VOID_ELEMENTS and not node.children:
            return open_tag + " />"
        return f"{open_tag}>{self._render_children(node.children)}</{node.tag}>"


class SlotHandle:
    """What ``hs.placeholder()`` returns.

    Any ``hs`` method called on the handle renders into the slot. For a
    ``"replace"`` slot (a placeholder) each call, and each ``with`` block,
    replaces what the slot held before.
    """

    def __init__(self, tree: RenderTree, slot: Slot, facade: Any):
        # Plain attribute writes would go through __getattr__ lookups; keep
        # internals out of the way of component names.
        object.__setattr__(self, "_tree", tree)
        object.__setattr__(self, "_slot", slot)
        object.__setattr__(self, "_facade", facade)

    @property
    def id(self) -> str:
        return self._slot.id

    def clear(self) -> None:
        self._tree.clear(self._slot)

    def __enter__(self) -> "SlotHandle":
        if self._slot.mode == "replace":
            self.clear()
        self._tree.push(self._slot)
        return self

    def __exit__(self, *exc) -> None:
        self._tree.pop(self._slot)

    def __getattr__(self, name: str):
        if isinstance(inspect.getattr_static(type(self._facade), name, None), property):
            # Properties such as ``nav_bar`` attach a node when read: read
            # them inside the slot so ``with handle.nav_bar:`` lands here.
            with self:
                return getattr(self._facade, name)
        target = getattr(self._facade, name)
        if _is_namespace(target):
            # ``handle.wa.button(...)``: a plugin namespace renders here too.
            return SlotHandle(self._tree, self._slot, target)
        if not callable(target):
            return target

        def call_in_slot(*args, **kwargs):
            if self._slot.mode == "replace":
                self.clear()
            self._tree.push(self._slot)
            try:
                return target(*args, **kwargs)
            finally:
                self._tree.pop(self._slot)

        return call_in_slot


def _is_namespace(obj: Any) -> bool:
    from hstream.components.components import ComponentsGeneric

    return isinstance(obj, ComponentsGeneric) and not isinstance(obj, type)
