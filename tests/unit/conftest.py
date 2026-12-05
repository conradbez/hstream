import pytest

from hstream.context import run_context
from hstream.tree import RenderTree


class Run:
    """Result of running a block of ``hs`` calls: the tree, HTML and session."""

    def __init__(self, tree, session, value):
        self.tree = tree
        self.session = session
        self.value = value
        self.html = tree.render()

    def index(self, text):
        position = self.html.find(text)
        assert position >= 0, f"{text!r} not in {self.html}"
        return position


@pytest.fixture
def run():
    def _run(fn, session=None, trigger=None):
        tree = RenderTree()
        session = {} if session is None else session
        with run_context(tree, session, trigger):
            value = fn()
        return Run(tree, session, value)

    return _run
