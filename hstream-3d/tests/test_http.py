"""A pick posted over plain HTTP (what the browser's htmx or an agent sends)."""

import json
import re

SCRIPT = """
from hstream import viewer3d, hs
pick = viewer3d.model_viewer("https://x/a.glb", key="mv", show_pick="pin")
hs.markdown(f"point={pick.point if pick else None}")
"""


def test_post_pick_json(app):
    c = app(SCRIPT)
    html = c.get("/").content.decode()
    assert "point=None" in html and 'component_id=mv"' in html
    body = {"new_value": json.dumps({"point": [1, 2, 3], "normal": [0, 1, 0]})}
    r = c.post("/set_component_value?component_id=mv", body).content.decode()
    assert re.search(r"point=\(1\.0, 2\.0, 3\.0\)", r)
    assert 'data-position="1m 2m 3m"' in r and ">pin<" in r
