"""Click a 3D model to pin a label there: `hstream run pick_demo.py`."""

from hstream import hs, viewer3d

ASTRONAUT = "https://modelviewer.dev/shared-assets/models/Astronaut.glb"
BOOMBOX = "https://assets.babylonjs.com/meshes/boombox.glb"

hs.markdown("# Click the model to drop a pin")
label = hs.text_input("Pin label", "Here", key="label")

hs.markdown("## Google `<model-viewer>`")
pick = viewer3d.model_viewer(ASTRONAUT, key="mv", height="360px", show_pick=label)
if pick:
    hs.markdown(
        f"point `{pick.point}` · normal `{pick.normal}` · "
        f"material `{pick.material}` · screen `{pick.screen}`"
    )

# Photograph the viewer as it looks now (camera angle, pin and all); the
# photo shows under the button.
snapshot = hs.screenshot(
    "Take a photo of the model", target="#container_for_mv", key="photo"
)
if snapshot:
    hs.markdown(f"Saved to `{snapshot}`")

hs.markdown("## Babylon.js Viewer v2")
pick = viewer3d.babylon(BOOMBOX, key="babylon", height="360px", show_pick=label)
if pick:
    hs.markdown(
        f"point `{pick.point}` · normal `{pick.normal}` · mesh `{pick.mesh}` · "
        f"face `{pick.face}` · screen `{pick.screen}`"
    )
