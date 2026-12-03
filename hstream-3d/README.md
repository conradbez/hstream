# hstream-3d

3D model viewers for [HStream](../README.md) apps, as `viewer3d.*`:
Google's [`<model-viewer>`](https://modelviewer.dev) and
[Babylon.js Viewer v2](https://doc.babylonjs.com/toolsAndResources/viewerV2).
Click the model and your script gets the 3D point that was hit.

```bash
pip install "hstream[3d]"
```

```python
from hstream import hs, viewer3d

pick = viewer3d.model_viewer(
    "https://modelviewer.dev/shared-assets/models/Astronaut.glb",
    show_pick="You clicked here",
)
if pick:
    hs.markdown(f"point {pick.point}, normal {pick.normal}")
```

`viewer3d.babylon(source, ...)` works the same way. Each viewer's script
loads from its CDN, only on pages that use it.

## Picking

A click (not an orbit drag) posts the hit; the viewer returns a `Pick`, or
`None` before the first click:

| Field | `model_viewer` | `babylon` |
| :--- | :--- | :--- |
| `point`, `normal` | model space | world space |
| `screen` | pixels from the viewer's top-left | same |
| `material` | material name | material name |
| `mesh`, `face` | not reported | mesh name, triangle index |
| `uv` | texture coordinates | texture coordinates |
| `surface` | `data-surface` id | surface hotspot (animated meshes only) |

Coordinates are glTF units (meters). A CAD model's "faces" are not glTF
triangles: `face` is the triangle, so map back to CAD faces yourself (for
example by material or mesh name).

## Annotations

```python
from hstream_3d import Annotation

viewer3d.babylon(
    url,
    annotations=[
        ((0, 1.2, 0), "Head"),  # (point, label)
        Annotation(pick, "Picked"),  # from a click
    ],
)
```

`show_pick=True` (or a label) pins the latest click. Pins are the viewers'
own hotspots, so they stay on the model as it rotates.

## Local files

`src`/`source` can be a local `.glb` (a `Path`, or a path string that
exists). HStream serves no files, so it is sent inline as a `data:` URL:
fine up to a few MB. Use self-contained `.glb`, not `.gltf` with separate
buffers. A changed file is picked up on the next rerun.

[`examples/build123d_part.py`](examples/build123d_part.py) builds a
parametric part with [build123d](https://github.com/gumyr/build123d) on every
input change, saves each build to `examples/models/`, and falls back to the
last saved model when build123d isn't installed or a build fails.

## Over plain HTTP (agents, curl)

`POST /set_component_value?component_id=<key>` with `new_value` set to
JSON: `{"point": [x, y, z], "normal": [x, y, z]}` (other fields optional).

## Examples

- `hstream run examples/pick_demo.py`: both viewers, click to pin a label.
- `hstream run examples/build123d_part.py`: parametric CAD part.
