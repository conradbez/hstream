"""A parametric part built with build123d and shown in 3D.

    hstream run build123d_part.py

build123d is optional (`pip install build123d`). Each parameter change tries
to import it and build the part. Every build is saved to ./models/ under a
name made from its parameters, so:

- a combination built before loads from disk without rebuilding,
- without build123d, or when a build fails, the last good model still shows,
- the default part ships with the example, so it shows on a fresh checkout.
"""

import hashlib
import json
import os
from pathlib import Path

from hstream import hs, viewer3d

MODELS = Path(__file__).parent / "models"


def model_path(params: dict) -> Path:
    digest = hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()
    return MODELS / f"plate-{digest[:12]}.glb"


def build(params: dict, path: Path) -> None:
    """Build the plate and save it as a GLB. Raises ImportError without build123d."""
    from build123d import Axis, Box, Color, Cylinder, Pos, export_gltf, fillet

    length, width, thickness = params["length"], params["width"], params["thickness"]
    part = Box(length, width, thickness)
    if params["fillet"] > 0:
        part = fillet(part.edges().filter_by(Axis.Z), radius=params["fillet"])
    holes = params["holes"]
    for i in range(holes):
        x = -length / 2 + length * (i + 1) / (holes + 1)
        part -= Pos(x, 0, 0) * Cylinder(params["hole_diameter"] / 2, thickness)
    part.color = Color(0.36, 0.52, 0.68)  # exported as the glTF material colour
    MODELS.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    export_gltf(part, str(tmp), binary=True)
    tmp.replace(path)  # never leave a half-written model behind


def last_good() -> Path | None:
    """The most recently built or shown model (newest file in ./models)."""
    return max(MODELS.glob("*.glb"), key=lambda p: p.stat().st_mtime, default=None)


hs.markdown("# Parametric plate (build123d)")
with hs.grid():
    length = hs.number_input("Length (mm)", 80, key="length")
    width = hs.number_input("Width (mm)", 40, key="width")
    thickness = hs.number_input("Thickness (mm)", 6, key="thickness")
with hs.grid():
    holes = hs.slider("Holes", 0, 6, 3, key="holes")
    hole_diameter = hs.number_input("Hole diameter (mm)", 8, key="hole_diameter")
    fillet_radius = hs.number_input("Corner fillet (mm)", 6, key="fillet")
viewer = hs.select_box(["model-viewer", "babylon"], "model-viewer", key="viewer")

params = {
    "length": length,
    "width": width,
    "thickness": thickness,
    "holes": holes,
    "hole_diameter": hole_diameter,
    "fillet": fillet_radius,
}
path = model_path(params)
status = hs.placeholder()

if path.is_file():
    os.utime(path)  # now the latest good model
else:
    try:
        build(params, path)
    except ImportError:
        status.markdown(
            "build123d isn't installed (`pip install build123d`), so these "
            "parameters can't be built. Showing the last saved model."
        )
    except Exception as error:  # a bad combination, e.g. a fillet too large
        status.markdown(
            f"Couldn't build this part: `{error}`. Showing the last good one."
        )

shown = path if path.is_file() else last_good()
if shown is None:
    hs.markdown("No saved model yet: install build123d to build one.")
else:
    show = viewer3d.model_viewer if viewer == "model-viewer" else viewer3d.babylon
    pick = show(shown, key=f"view_{viewer}", height="420px", show_pick=True)
    if shown != path:
        hs.markdown(f"Showing `{shown.name}`.")
    if pick:
        hs.markdown(
            f"Clicked at `{pick.point}` (glTF units: meters), normal `{pick.normal}`."
        )
