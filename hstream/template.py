from pathlib import Path

from yattag.simpledoc import html_escape

TEMPLATES_DIR = Path(__file__).parent / "templates"

_page_html = (TEMPLATES_DIR / "format_html.html").read_text()
_error_html = (TEMPLATES_DIR / "error_html.html").read_text()


def render_page(app_html: str, title: str = "HStream") -> str:
    """The full document served on ``GET /``, with ``#hs-app`` pre-rendered."""
    return _page_html.replace("{{ title }}", html_escape(title)).replace(
        "{{ app_html }}", app_html
    )


def error_card(inner_html: str) -> str:
    """Wrap already-escaped HTML in the error card."""
    return _error_html.replace("{error}", inner_html)
