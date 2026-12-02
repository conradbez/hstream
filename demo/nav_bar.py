"""Browse the other demos from a nav bar: `hstream run demo/nav_bar.py`."""

import runpy
from pathlib import Path

from hstream import hs

demo_dir = Path(__file__).parent
demos = sorted(
    p.name
    for p in demo_dir.glob("*.py")
    if p.name != Path(__file__).name and " " not in p.name
)

choice = hs.nav(demos, default_value="example.py", key="demo")

# run_path executes the demo on every rerun (an import would only run it once
# per process) and its hs calls render into this request's page.
runpy.run_path(str(demo_dir / choice))
