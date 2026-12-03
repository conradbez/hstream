"""viewer3d components: rendering, pick parsing, annotations, local files."""

import json
import re
from html import unescape

from hstream_3d import Annotation, Pick, model_url, viewer3d

from hstream import hs

MV_PICK = {
    "viewer": "model-viewer",
    "point": [0.1, 1.2, 0.05],
    "normal": [0, 0, 1],
    "material": "Skin",
    "surface": "0 0 1 2 3 0.2 0.3 0.5",
    "screen": [10, 20],
}
BJS_PICK = {
    "viewer": "babylon",
    "point": [1, 2, 3],
    "normal": [0, 1, 0],
    "mesh": "BoomBox",
    "face": 12,
    "surface": {
        "type": "surface",
        "meshIndex": 1,
        "pointIndex": [3, 4, 5],
        "barycentric": [0.2, 0.3, 0.5],
    },
}


def test_namespace_found_through_hs():
    assert hs.viewer3d is viewer3d
    from hstream import viewer3d as again

    assert again is viewer3d


def test_model_viewer_renders_pickable_element(run):
    r = run(lambda: viewer3d.model_viewer("https://x/a.glb", key="mv"))
    assert r.value is None
    assert '<model-viewer id="container_for_mv"' in r.html
    assert 'hx-post="/set_component_value?component_id=mv"' in r.html
    assert 'hx-trigger="hs-pick"' in r.html and 'src="https://x/a.glb"' in r.html
    assert "model-viewer.min.js" in r.html and "hs-pick" in r.html
    assert "<div" not in r.html.split("<main")[1].split("</main>")[0]


def test_not_pickable_has_no_post(run):
    r = run(lambda: viewer3d.babylon("https://x/a.glb", key="b", pickable=False))
    assert "hx-post" not in r.html and "<babylon-viewer" in r.html


def test_returns_parsed_pick(run):
    r = run(lambda: viewer3d.babylon("u.glb", key="b"), {"b": json.dumps(BJS_PICK)})
    assert r.value == Pick.parse(BJS_PICK)
    assert r.value.point == (1.0, 2.0, 3.0) and r.value.mesh == "BoomBox"
    assert r.value.face == 12


def test_pick_parse_tolerates_junk():
    assert Pick.parse(None) is None
    assert Pick.parse("not json") is None
    assert Pick.parse({"normal": [0, 1, 0]}) is None  # no point
    pick = Pick.parse(json.dumps(MV_PICK))
    assert pick.screen == (10.0, 20.0) and pick.material == "Skin"
    assert Pick.parse(pick) is pick


def test_model_viewer_annotations_and_show_pick(run):
    def app():
        return viewer3d.model_viewer(
            "u.glb",
            key="mv",
            annotations=[((0, 1, 2), "Tip")],
            show_pick="Here",
        )

    r = run(app, {"mv": json.dumps(MV_PICK)})
    assert (
        'slot="hotspot-0-' in r.html
        and 'slot="hotspot-1-' in r.html
        and 'data-position="0m 1m 2m"' in r.html
    )
    assert ">Tip<" in r.html and ">Here<" in r.html
    assert 'data-position="0.1m 1.2m 0.05m"' in r.html
    assert "data-surface" not in r.html  # surface ids are opt-in for model-viewer


def test_model_viewer_explicit_surface(run):
    pick = Pick.parse(MV_PICK)
    r = run(
        lambda: viewer3d.model_viewer(
            "u.glb", key="mv", annotations=[Annotation(pick, "x", surface=pick.surface)]
        )
    )
    assert 'data-surface="0 0 1 2 3 0.2 0.3 0.5"' in r.html


def test_babylon_hotspots(run):
    r = run(
        lambda: viewer3d.babylon(
            "u.glb", key="b", annotations=[((1, 2, 3), "A")], show_pick=True
        ),
        {"b": json.dumps(BJS_PICK)},
    )
    hotspots = json.loads(unescape(re.search(r'hotspots="([^"]+)"', r.html).group(1)))
    first, second = hotspots.values()  # named hs<index>-<hash of position>
    assert first["type"] == "world" and first["position"] == [1, 2, 3]
    assert second["type"] == "surface"  # the pick's surface reference
    assert r.html.count("<babylon-viewer-annotation") == 2


def test_local_file_becomes_data_url(run, tmp_path):
    glb = tmp_path / "part.glb"
    glb.write_bytes(b"glTF-binary")
    url, ext = model_url(glb)
    assert url.startswith("data:model/gltf-binary;base64,") and ext == ".glb"
    assert model_url(str(glb))[0] == url
    assert model_url("https://x/a.glb") == ("https://x/a.glb", None)
    assert model_url("missing.glb") == ("missing.glb", None)
    r = run(lambda: viewer3d.babylon(glb, key="b"))
    assert 'source="data:model/gltf-binary' in r.html and 'extension=".glb"' in r.html


def test_moved_pin_gets_new_name(run):
    def html(point):
        return run(
            lambda: viewer3d.model_viewer("u.glb", key="mv", annotations=[point])
        ).html

    assert html((0, 1, 2)) == html((0, 1, 2))
    assert html((0, 1, 2)) != html((0, 1, 3))  # new id/slot: the viewer re-reads it


def test_pickable_model_viewer_disables_tap_recenter(run):
    assert "disable-tap" in run(lambda: viewer3d.model_viewer("u.glb", key="a")).html
    off = run(lambda: viewer3d.model_viewer("u.glb", key="a", pickable=False)).html
    assert "disable-tap" not in off


def test_local_file_change_is_picked_up(tmp_path):
    glb = tmp_path / "part.glb"
    glb.write_bytes(b"one")
    first = model_url(glb)[0]
    glb.write_bytes(b"second version")
    assert model_url(glb)[0] != first
