"""3D model viewers for HStream: Google's ``<model-viewer>`` and Babylon.js
Viewer v2 (``<babylon-viewer>``), as ``viewer3d.*``.

::

    from hstream import hs, viewer3d
    from hstream_3d import Annotation

    pick = viewer3d.model_viewer("https://modelviewer.dev/shared-assets/models/Astronaut.glb")
    if pick:
        hs.markdown(f"You clicked {pick.point}")

Clicking the model posts the 3D hit to the server; the viewer returns it as
a :class:`Pick` (``None`` until the first click). ``annotations=`` pins labels
onto the model. Each viewer loads from a CDN, only on pages that use it.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Any, Iterable, Optional, Sequence, Tuple, Union
from urllib.parse import quote

from hstream import ComponentNamespace, component_wrapper, register_namespace
from hstream.context import current_tree

MODEL_VIEWER_VERSION = "4.4.0"
BABYLON_VIEWER_VERSION = "9.38.1"

MODEL_VIEWER_JS = (
    "https://cdn.jsdelivr.net/npm/@google/model-viewer@"
    f"{MODEL_VIEWER_VERSION}/dist/model-viewer.min.js"
)
BABYLON_VIEWER_JS = (
    "https://cdn.jsdelivr.net/npm/@babylonjs/viewer@"
    f"{BABYLON_VIEWER_VERSION}/dist/babylon-viewer.esm.min.js"
)


def _read_js(name: str) -> str:
    """A bundled script without its blank and comment-only lines."""
    return "\n".join(
        line
        for line in files("hstream_3d").joinpath(name).read_text().splitlines()
        if line.strip() and not line.strip().startswith("//")
    )


_PICK_JS = _read_js("pick.js")
# Lets hs.screenshot capture the viewers (see hstream/components/screenshot.js).
_SCREENSHOT_JS = _read_js("screenshot.js")

# Viewers have no size of their own; annotations are a dot with a label.
_CSS = """<style>
model-viewer[hs-viewer], babylon-viewer[hs-viewer] {
  display: block; width: 100%; margin-block-end: var(--pico-spacing, 1rem);
  border-radius: var(--pico-border-radius, 0.25rem);
}
.hs-annotation {
  all: unset; display: block; box-sizing: border-box; position: relative;
  width: 14px; height: 14px; border-radius: 50%; cursor: default;
  background: var(--pico-primary, #1095c1); border: 2px solid #fff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.4);
}
.hs-annotation > span {
  position: absolute; left: 18px; top: 50%; transform: translateY(-50%);
  white-space: nowrap; padding: 1px 8px; border-radius: 4px;
  background: rgba(0, 0, 0, 0.75); color: #fff; font-size: 0.8rem;
}
.hs-annotation > span:empty { display: none; }
model-viewer .hs-annotation:not([data-visible]) { opacity: 0.35; }
</style>"""

Vec3 = Tuple[float, float, float]


@dataclass(frozen=True)
class Pick:
    """Where a click hit the model.

    ``point`` and ``normal`` are in the viewer's coordinates (model space for
    ``<model-viewer>``, world space for Babylon), so they can be passed
    straight back as an :class:`Annotation`. ``screen`` is the click in pixels
    from the viewer's top-left corner.
    """

    point: Vec3
    normal: Optional[Vec3] = None
    screen: Optional[Tuple[float, float]] = None
    #: Babylon: the mesh's name. (<model-viewer> doesn't report meshes.)
    mesh: Optional[str] = None
    material: Optional[str] = None
    #: Babylon: the triangle index in the mesh.
    face: Optional[int] = None
    uv: Optional[Tuple[float, float]] = None
    #: A reference that follows an animated mesh: a ``data-surface`` string
    #: for <model-viewer>, a "surface" hotspot dict for Babylon (sent only for
    #: skinned/morphing meshes). Babylon pins use it automatically;
    #: <model-viewer> only via ``Annotation(pick, surface=pick.surface)``.
    surface: Any = None
    viewer: Optional[str] = None
    raw: dict = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def parse(cls, value: Any) -> Optional["Pick"]:
        """A ``Pick`` from the posted JSON (or a dict), else ``None``."""
        if isinstance(value, Pick):
            return value
        if isinstance(value, str):
            if not value.strip():
                return None
            try:
                value = json.loads(value)
            except ValueError:
                return None
        if not isinstance(value, dict):
            return None
        point = _vec(value.get("point"), 3)
        if point is None:
            return None
        face = value.get("face")
        return cls(
            point=point,
            normal=_vec(value.get("normal"), 3),
            screen=_vec(value.get("screen"), 2),
            mesh=value.get("mesh"),
            material=value.get("material"),
            face=face if isinstance(face, int) else None,
            uv=_vec(value.get("uv"), 2),
            surface=value.get("surface"),
            viewer=value.get("viewer"),
            raw=value,
        )


@dataclass(frozen=True)
class Annotation:
    """A label pinned to a point on the model.

    ``Annotation((0, 1.2, 0), "Head")``, or from a click:
    ``Annotation(pick, "Here")`` (uses the pick's point, normal and surface).
    """

    point: Union[Vec3, Pick]
    label: str = ""
    normal: Optional[Vec3] = None
    #: Pin to a surface that moves with the mesh. From a Babylon pick this is
    #: used automatically; a <model-viewer> surface id only when passed here.
    surface: Any = None

    @property
    def explicit_surface(self) -> bool:
        return getattr(self, "_explicit_surface", self.surface is not None)

    def resolved(self) -> "Annotation":
        if not isinstance(self.point, Pick):
            return self
        pick = self.point
        note = Annotation(
            pick.point,
            self.label,
            self.normal or pick.normal,
            self.surface if self.surface is not None else pick.surface,
        )
        object.__setattr__(note, "_explicit_surface", self.surface is not None)
        return note


def _vec(value: Any, size: int) -> Optional[tuple]:
    if not isinstance(value, (list, tuple)) or len(value) != size:
        return None
    try:
        return tuple(float(v) for v in value)
    except (TypeError, ValueError):
        return None


def _annotations(items: Optional[Iterable[Any]]) -> list:
    result = []
    for item in items or ():
        if isinstance(item, Annotation):
            result.append(item.resolved())
        elif isinstance(item, Pick):
            result.append(Annotation(item).resolved())
        elif isinstance(item, dict):
            result.append(
                Annotation(
                    tuple(item["point"]),
                    item.get("label", ""),
                    item.get("normal"),
                    item.get("surface"),
                )
            )
        elif (
            len(item) == 2
            and isinstance(item[1], str)
            and isinstance(item[0], (list, tuple, Pick))
        ):  # (point_or_pick, label)
            point = item[0] if isinstance(item[0], Pick) else tuple(item[0])
            result.append(Annotation(point, item[1]).resolved())
        else:  # a bare (x, y, z)
            result.append(Annotation(tuple(item)))
    return result


def _notes(annotations, show_pick, stored) -> list:
    """The annotations to render, plus the latest pick when ``show_pick``."""
    notes = _annotations(annotations)
    pick = Pick.parse(stored)
    if show_pick and pick is not None:
        label = show_pick if isinstance(show_pick, str) else ""
        notes.append(Annotation(pick, label).resolved())
    return notes


_MIME = {".glb": "model/gltf-binary", ".gltf": "model/gltf+json"}
_data_urls: dict = {}


def model_url(src: Union[str, os.PathLike]) -> Tuple[str, Optional[str]]:
    """``(url, extension)`` for a viewer's ``src``.

    URLs pass through. A local file (a ``Path``, or a string that is an
    existing path) becomes a ``data:`` URL, since HStream serves no files:
    fine for models up to a few MB, sent with each page update. Use a
    self-contained ``.glb``; a ``.gltf`` with separate buffer files won't
    load. ``extension`` tells Babylon the format (a data URL has no name).
    """
    if not isinstance(src, os.PathLike):
        text = str(src)
        if (
            "://" in text
            or text.startswith(("data:", "blob:"))
            or not os.path.isfile(text)
        ):
            return text, None  # a URL (absolute or relative to the page)
    path = Path(src)
    if not path.is_file():
        return os.fspath(src), None
    stat = path.stat()
    cache_key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    url = _data_urls.pop(cache_key, None)
    if url is None:
        mime = _MIME.get(path.suffix.lower(), "application/octet-stream")
        url = f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode(
            "ascii"
        )
    _data_urls[cache_key] = url  # most recently used last
    while len(_data_urls) > 8:
        _data_urls.pop(next(iter(_data_urls)))
    return url, path.suffix.lower() or None


def _pin_id(i: int, note: "Annotation") -> str:
    """A name for pin ``i`` that changes when the pin moves.

    Neither viewer re-reads a hotspot whose position attribute changes in
    place, so a moved pin must arrive as a new element (the morph removes the
    old one and inserts this), which the viewer picks up as a new hotspot.
    """
    where = repr((note.point, note.normal, note.surface)).encode()
    return f"{i}-{hashlib.sha1(where).hexdigest()[:8]}"


def _attr_name(name: str) -> str:
    if name in ("klass", "class_"):
        return "class"
    return name.rstrip("_").replace("_", "-")


def _attrs(values: dict) -> list:
    """Attribute tuples: ``True`` -> present, ``False``/``None`` -> absent."""
    pairs = []
    for name, value in values.items():
        if value is None or value is False:
            continue
        pairs.append((name, "" if value is True else str(value)))
    return pairs


def _num(value: float) -> str:
    return f"{value:g}"


class Viewer3D(ComponentNamespace):
    """``viewer3d``: 3D model viewers whose clicks come back as a :class:`Pick`."""

    Pick = Pick
    Annotation = Annotation

    def _setup(self, script_url: str) -> None:
        tree = current_tree()
        tree.add_asset(f'<script type="module" src="{script_url}"></script>')
        tree.add_asset(f"<script>{_PICK_JS}</script>")
        tree.add_asset(f"<script>{_SCREENSHOT_JS}</script>")
        tree.add_asset(_CSS)

    def _viewer_attrs(self, key, pickable, height, named, extra) -> list:
        url = f"/set_component_value?component_id={quote(str(key))}"
        style = f"height: {height}"
        if extra.get("style"):
            style = f"{style}; {extra.pop('style')}"
        pairs = [("hs-viewer", "")]
        if pickable:
            pairs += [
                ("hs-pick", ""),
                ("hx-post", url),
                ("hx-trigger", "hs-pick"),
                ("hx-vals", "js:{new_value: JSON.stringify(ctx.sourceEvent.detail)}"),
            ]
        pairs.append(("style", style))
        pairs += _attrs(named)
        pairs += _attrs({_attr_name(k): v for k, v in extra.items()})
        return pairs

    @component_wrapper(tag="model-viewer")
    def model_viewer(
        self,
        src: Union[str, os.PathLike],
        *,
        key: Optional[str] = None,
        annotations: Optional[Sequence[Any]] = None,
        show_pick: Union[bool, str] = False,
        pickable: bool = True,
        height: str = "400px",
        alt: str = "3D model",
        camera_controls: bool = True,
        auto_rotate: Optional[bool] = None,
        autoplay: Optional[bool] = None,
        animation_name: Optional[str] = None,
        ar: Optional[bool] = None,
        poster: Optional[str] = None,
        environment_image: Optional[str] = None,
        skybox_image: Optional[str] = None,
        exposure: Optional[float] = None,
        shadow_intensity: Optional[float] = None,
        camera_orbit: Optional[str] = None,
        camera_target: Optional[str] = None,
        field_of_view: Optional[str] = None,
        touch_action: str = "pan-y",
        **attrs: Any,
    ) -> Optional[Pick]:
        """Google's ``<model-viewer>`` (glTF/GLB): https://modelviewer.dev

        ``src`` is a URL or a local ``.glb`` file (see :func:`model_url`).

        Returns the last :class:`Pick` (where the user clicked the model), or
        ``None``. ``annotations`` pins labels: a list of :class:`Annotation`,
        picks, or ``(x, y, z)`` points in model space; ``show_pick=True`` (or a label string) pins
        the latest click. Any other
        ``<model-viewer>`` attribute is a keyword argument (``ar_modes=...``,
        ``interaction_prompt="none"``); see https://modelviewer.dev/docs/.
        """
        self._setup(MODEL_VIEWER_JS)
        notes = _notes(annotations, show_pick, attrs.pop("value", None))
        named = {
            "src": model_url(src)[0],
            "alt": alt,
            "camera-controls": camera_controls,
            "auto-rotate": auto_rotate,
            "autoplay": autoplay,
            "animation-name": animation_name,
            "ar": ar,
            "poster": poster,
            "environment-image": environment_image,
            "skybox-image": skybox_image,
            "exposure": exposure,
            "shadow-intensity": shadow_intensity,
            "camera-orbit": camera_orbit,
            "camera-target": camera_target,
            "field-of-view": field_of_view,
            "touch-action": touch_action,
            # A click picks, so it mustn't also recentre the camera on the
            # clicked point (model-viewer's default), which drags every new
            # pin to the middle of the view.
            "disable-tap": bool(pickable and camera_controls),
        }
        tree = current_tree()
        tree.attr(*self._viewer_attrs(key, pickable, height, named, attrs))
        for i, note in enumerate(notes):
            normal = note.normal or (0.0, 1.0, 0.0)
            pairs = [
                ("id", f"{key}_annotation_{_pin_id(i, note)}"),
                ("slot", f"hotspot-{_pin_id(i, note)}"),
                ("class", "hs-annotation"),
                ("type", "button"),
            ]
            # data-position (model space, exactly where the pick hit). A
            # model-viewer surface id (data-surface) is only for animated
            # models and is opt-in: Annotation(..., surface=pick.surface).
            pairs += [
                ("data-position", " ".join(f"{_num(v)}m" for v in note.point)),
                ("data-normal", " ".join(f"{_num(v)}m" for v in normal)),
            ]
            if isinstance(note.surface, str) and note.explicit_surface:
                pairs.append(("data-surface", note.surface))
            with tree.tag("button", *pairs):
                with tree.tag("span"):
                    tree.text(note.label)
        return Pick.parse

    @component_wrapper(tag="babylon-viewer")
    def babylon(
        self,
        source: Union[str, os.PathLike],
        *,
        key: Optional[str] = None,
        annotations: Optional[Sequence[Any]] = None,
        show_pick: Union[bool, str] = False,
        pickable: bool = True,
        height: str = "400px",
        environment: Optional[str] = None,
        environment_lighting: Optional[str] = None,
        environment_skybox: Optional[str] = None,
        environment_intensity: Optional[float] = None,
        skybox_blur: Optional[float] = None,
        tone_mapping: Optional[str] = None,
        shadow_quality: Optional[str] = None,
        clear_color: Optional[str] = None,
        camera_auto_orbit: Optional[bool] = None,
        animation_auto_play: Optional[bool] = None,
        selected_animation: Optional[int] = None,
        **attrs: Any,
    ) -> Optional[Pick]:
        """Babylon.js Viewer v2 (``<babylon-viewer>``): https://doc.babylonjs.com/toolsAndResources/viewerV2

        ``source`` is a URL or a local ``.glb`` file (see :func:`model_url`).

        Returns the last :class:`Pick` (Babylon's ``pickInfo``: world-space
        point and normal, mesh name, face index, uv, screen position), or
        ``None``. ``annotations`` pins labels (world space); an annotation made
        from a pick follows the mesh surface as it animates; ``show_pick=True`` (or a label string) pins
        the latest click. Other
        ``<babylon-viewer>`` attributes are keyword arguments.
        """
        self._setup(BABYLON_VIEWER_JS)
        notes = _notes(annotations, show_pick, attrs.pop("value", None))
        hotspots = {}
        for i, note in enumerate(notes):
            if (
                isinstance(note.surface, dict)
                and note.surface.get("meshIndex", -1) >= 0
            ):
                hotspots[f"hs{_pin_id(i, note)}"] = {**note.surface, "type": "surface"}
            else:
                hotspots[f"hs{_pin_id(i, note)}"] = {
                    "type": "world",
                    "position": list(note.point),
                    "normal": list(note.normal or (0.0, 1.0, 0.0)),
                }
        source_url, extension = model_url(source)
        named = {
            "source": source_url,
            "extension": extension if source_url.startswith("data:") else None,
            "environment": environment,
            "environment-lighting": environment_lighting,
            "environment-skybox": environment_skybox,
            "environment-intensity": environment_intensity,
            "skybox-blur": skybox_blur,
            "tone-mapping": tone_mapping,
            "shadow-quality": shadow_quality,
            "clear-color": clear_color,
            "camera-auto-orbit": camera_auto_orbit,
            "animation-auto-play": animation_auto_play,
            "selected-animation": selected_animation,
            "hotspots": json.dumps(hotspots, separators=(",", ":"))
            if hotspots
            else None,
        }
        tree = current_tree()
        tree.attr(*self._viewer_attrs(key, pickable, height, named, attrs))
        for i, note in enumerate(notes):
            with tree.tag(
                "babylon-viewer-annotation",
                ("id", f"{key}_annotation_{_pin_id(i, note)}"),
                ("hotspot", f"hs{_pin_id(i, note)}"),
            ):
                with tree.tag("div", ("class", "hs-annotation")):
                    with tree.tag("span"):
                        tree.text(note.label)
        return Pick.parse


viewer3d = register_namespace("viewer3d", Viewer3D())

__all__ = [
    "viewer3d",
    "Viewer3D",
    "Pick",
    "Annotation",
    "model_url",
    "MODEL_VIEWER_VERSION",
    "BABYLON_VIEWER_VERSION",
]
