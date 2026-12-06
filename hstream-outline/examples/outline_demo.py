from hstream_outline import walk

from hstream import hs

hs.markdown("# Outline")
hs.markdown(
    "Enter: new bullet · Tab / Shift+Tab: nest · Alt+Shift+↑/↓: move · "
    "Shift+Enter: notes (paragraphs, markdown) · ⌘/Ctrl+Enter: leave notes"
)

tree = hs.outline(
    [
        {"title": "Groceries", "children": ["Eggs", "Coffee"]},
        {
            "title": "Work",
            "text": "Due **Friday**",
            "children": [
                {"title": "Write the report", "children": ["Intro", "Results"]},
                "Email the team",
            ],
        },
    ],
    key="todo",
)


hs.markdown("## As the script sees it")
hs.markdown(
    "\n".join(f"{'    ' * d}- {n['title'] or '_(untitled)_'}" for d, n in walk(tree))
)
