"""Placeholders and the nav bar: `hstream run demo/placeholders.py`."""

import time

from hstream import hs

page = hs.nav(["Tasks", "About"], default_value="Tasks", key="page")

if page == "About":
    hs.markdown(
        "`hs.placeholder()` reserves a spot you can fill or overwrite later; "
        "`hs.nav_bar` is the page's nav region."
    )
else:
    # Reserve the summary line at the top; fill it once we know the numbers.
    summary = hs.placeholder()

    hs.markdown("## Tasks")
    tasks = ["Write script", "Run it", "Share the URL"]
    done = [task for task in tasks if hs.checkbox(task, key=f"task-{task}")]

    status = hs.placeholder()
    if hs.button("Check progress", key="check"):
        time.sleep(0.5)  # the spinner shows while the script runs
        with status:
            hs.markdown(f"Checked at {time.strftime('%H:%M:%S')}")
            if len(done) == len(tasks):
                hs.markdown("**All done!**")

    summary.markdown(f"**{len(done)} of {len(tasks)}** tasks done")

# Written last, rendered in the nav bar at the top of the page.
with hs.nav_bar:
    hs.markdown(f"*{page}*")
