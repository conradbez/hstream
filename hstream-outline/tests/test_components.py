import json

from hstream_outline import normalize, walk

from hstream import hs


def test_normalize_shorthand_and_stable_ids():
    nodes = normalize(["A", {"title": "B", "children": ["C"]}])
    assert [n["title"] for n in nodes] == ["A", "B"]
    assert nodes[1]["children"][0] == {
        "id": "n1_0",
        "title": "C",
        "text": "",
        "collapsed": False,
        "children": [],
    }
    assert normalize(["A", {"title": "B", "children": ["C"]}]) == nodes


def test_normalize_json_and_garbage():
    assert normalize('[{"id":"x","title":"T"}]')[0]["id"] == "x"
    assert normalize("not json") == []
    assert normalize(None) == []


def test_walk_depths():
    nodes = normalize(
        [{"title": "A", "children": [{"title": "B", "children": ["C"]}]}, "D"]
    )
    assert [(d, n["title"]) for d, n in walk(nodes)] == [
        (0, "A"),
        (1, "B"),
        (2, "C"),
        (0, "D"),
    ]


def test_renders_element_value_and_fallback(run):
    r = run(lambda: hs.outline(["Hello <b>"], key="o"))
    assert r.value[0]["title"] == "Hello <b>"
    assert '<hs-outline id="container_for_o"' in r.html
    assert 'hx-trigger="hs-change"' in r.html
    assert "/set_component_value?component_id=o" in r.html
    assert "<strong>Hello &lt;b&gt;</strong>" in r.html  # fallback list, escaped
    assert '<script type="module">' in r.html


def test_session_value_wins(run):
    posted = json.dumps([{"id": "z", "title": "From browser", "children": []}])
    r = run(lambda: hs.outline(["Default"], key="o"), {"o": posted})
    assert [n["title"] for n in r.value] == ["From browser"]


def test_post_round_trip(app):
    client = app(
        "from hstream import hs\nt = hs.outline(['A'], key='o')\nhs.markdown(f'count={len(t)}')\n"
    )
    page = client.get("/").content.decode()
    assert "count=1" in page
    token = page.split('name="hs_state" value="')[1].split('"')[0]
    body = json.dumps([{"title": "A"}, {"title": "B", "children": [{"title": "C"}]}])
    resp = client.post(
        "/set_component_value?component_id=o", {"new_value": body, "hs_state": token}
    ).content.decode()
    assert "count=2" in resp
    assert "<strong>C</strong>" in resp
