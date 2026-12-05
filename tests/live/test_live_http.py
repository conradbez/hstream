"""Real `hstream run` process over plain HTTP, no browser, no JavaScript (T-HTTP-01..03, T-CONC-01, T-CLI-01/02)."""

import re
import threading
import urllib.parse
import urllib.request
from html import unescape

from ..conftest import start_server, stop_server, write_py_script

HELLO = """
from hstream import hs
page = hs.nav(["Home", "About"], default_value="Home", key="nav")
if page == "Home":
    name = hs.text_input("What's your name?")
    hs.markdown(f"Hello, **{name}**!")
else:
    hs.markdown("ABOUT PAGE")
"""


class Agent:
    """All an LLM agent needs to drive an app: no cookies, no JavaScript.

    It posts back the page's hidden ``hs_state`` field, as a form would.
    """

    def __init__(self, base):
        self.base = base
        self.state = None

    def _read(self, response):
        html = response.read().decode()
        match = re.search(r'name="hs_state" value="([^"]*)"', html)
        if match:
            self.state = unescape(match.group(1))
        assert not response.headers.get("Set-Cookie")
        return response.status, html

    def get(self, path="/"):
        with urllib.request.urlopen(self.base + path) as r:
            return self._read(r)

    def post(self, path, **data):
        if self.state is not None:
            data.setdefault("hs_state", self.state)
        body = urllib.parse.urlencode(data).encode()
        with urllib.request.urlopen(self.base + path, data=body) as r:
            return self._read(r)


def hx_posts(html):
    return [unescape(u) for u in re.findall(r'hx-post="([^"]+)"', html)]


def test_agent_workflow_over_real_http(live_server):  # T-HTTP-01/02/03
    write_py_script(HELLO)
    agent = Agent(live_server)

    status, html = agent.get("/")
    assert status == 200 and html.startswith("<!DOCTYPE html>")
    assert "What&#x27;s your name?" in html or "What's your name?" in html

    text_url = next(u for u in hx_posts(html) if "new_value=" not in u)
    status, html = agent.post(text_url, new_value="Agent42")
    assert status == 200
    assert "Hello, <strong>Agent42</strong>!" in html

    about_url = next(u for u in hx_posts(html) if "new_value=About" in u)
    _, html = agent.post(about_url)
    assert "ABOUT PAGE" in html

    home_url = next(u for u in hx_posts(html) if "new_value=Home" in u)
    _, html = agent.post(home_url)
    assert "Hello, <strong>Agent42</strong>!" in html  # carried in hs_state


def test_concurrent_agents_over_real_http(live_server):  # T-CONC-01
    write_py_script(
        """
import time
from hstream import hs
name = hs.text_input("Name", key="name")
time.sleep(0.1)
hs.markdown(f"NAME=[{name}]")
"""
    )
    seen, errors = {}, []

    def run(name):
        try:
            agent = Agent(live_server)
            agent.get("/")
            seen[name] = [
                agent.post("/set_component_value?component_id=name", new_value=name)[1]
                for _ in range(3)
            ]
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=run, args=(n,)) for n in ("Alice", "Bob")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    for name, other in (("Alice", "Bob"), ("Bob", "Alice")):
        assert all(f"NAME=[{name}]" in h and other not in h for h in seen[name])


def test_script_path_with_spaces_and_custom_port(tmp_path):  # T-CLI-01, T-CLI-02
    script = tmp_path / "my app.py"
    script.write_text("from hstream import hs\nhs.markdown('SPACES OK')\n")
    process = start_server(script, 9123)
    try:
        status, html = Agent("http://127.0.0.1:9123").get("/")
        assert status == 200 and "SPACES OK" in html
    finally:
        stop_server(process)
