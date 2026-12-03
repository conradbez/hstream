"""Generate ``wa.*`` (``hs.wa.*``) components from Web Awesome's ``custom-elements.json``.

Usage (from ``hstream-webawesome/``)::

    python scripts/generate.py                     # version in _wa_version.py
    python scripts/generate.py --version 3.16.0    # download that release
    python scripts/generate.py --manifest path/to/custom-elements.json

It writes ``src/hstream_webawesome/_generated.py`` (one method per component,
with typed keyword arguments and a docstring from the manifest) and
``_wa_version.py``. Behaviour lives in hand-written code: ``_base.py`` renders
elements and form controls; ``__init__.py`` overrides the few components that
need more than the generic treatment.

How components are classified:

* A **form control** is a component with a ``name`` attribute and a ``change``
  event. It becomes a stateful ``@component_wrapper(tag=...)`` method whose
  value is kept in the session. Its *kind* (how the value is sent and parsed)
  comes from ``CONTROL_KINDS`` below, or, for controls not listed there (a
  newer Web Awesome version), from its attributes: ``checked`` -> bool,
  numeric ``value`` -> number, array ``value`` -> list, else text. The script
  prints any control it had to guess, so they get a look.
* ``wa-button`` is an ``action`` (one-shot, like ``hs.button``).
* Everything else is a plain element: a ``TagContext`` for ``with`` blocks,
  with optional text content.

Every component is also generated as a plain element on ``wa.raw``.
"""

from __future__ import annotations

import argparse
import io
import json
import keyword
import re
import shutil
import subprocess
import sys
import tarfile
import textwrap
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "hstream_webawesome"
NPM_PACKAGE = "@awesome.me/webawesome"

# How each known form control's value travels. See _base.WebAwesomeBase._control.
CONTROL_KINDS = {
    "wa-button": "action",
    "wa-checkbox": "bool",
    "wa-switch": "bool",
    "wa-input": "text",
    "wa-textarea": "text",
    "wa-color-picker": "text",
    "wa-known-date": "text",
    "wa-otp-input": "text",
    "wa-time-input": "text",
    "wa-number-input": "number",
    "wa-slider": "number",
    "wa-rating": "number",
    "wa-select": "choice",
    "wa-radio-group": "choice",
    "wa-tag-input": "list",
}
# Choice controls: the child element each option becomes.
OPTION_TAGS = {"wa-select": "wa-option", "wa-radio-group": "wa-radio"}
# Number controls that read as 0 (or their min) before the user moves them.
ZERO_DEFAULT = {"wa-slider", "wa-rating"}
# Attributes never offered as keyword arguments: global HTML attributes
# (pass them through **attrs) and SSR-only switches.
SKIP_ATTRS = {"dir", "lang", "did-ssr", "with-label", "with-hint", "title"}
# Attributes a stateful control sets itself from the session.
STATE_ATTRS = {"value", "name", "checked", "min-value", "max-value"}
# Python parameter names the generated methods use themselves.
RESERVED = {"self", "content", "label", "key", "default_value", "options", "attrs"}
RAW_RESERVED = {"self", "content", "attrs"}


def load_manifest(args) -> tuple[dict, str]:
    if args.manifest:
        manifest = json.loads(Path(args.manifest).read_text())
        version = args.version or _read_version()
        return manifest, version
    version = args.version or _read_version()
    url = f"https://registry.npmjs.org/{NPM_PACKAGE}/-/webawesome-{version}.tgz"
    print(f"downloading {url}", file=sys.stderr)
    with urllib.request.urlopen(url) as response:
        data = response.read()
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        member = tar.extractfile("package/dist/custom-elements.json")
        return json.load(member), version


def _read_version() -> str:
    text = (PACKAGE / "_wa_version.py").read_text()
    return re.search(r'WA_VERSION = "([^"]+)"', text).group(1)


# -- types ---------------------------------------------------------------


def py_type(ts: str | None) -> str:
    """A Python annotation for a TypeScript type from the manifest."""
    if not ts:
        return "Any"
    parts = [p.strip() for p in ts.replace("\n", " ").split("|") if p.strip()]
    parts = [p for p in parts if p not in ("null", "undefined")]
    literals = [p for p in parts if re.fullmatch(r"'[^']*'", p)]
    if parts and len(literals) == len(parts):
        return "Literal[" + ", ".join(f'"{p[1:-1]}"' for p in literals) + "]"
    simple = {"boolean": "bool", "number": "float", "string": "str"}
    mapped = {simple.get(p) for p in parts}
    if None in mapped:
        # Mixed literal + number (step: number | 'any') or object types.
        if literals and mapped - {None} <= {"float", "str"}:
            return "Union[float, str]"
        return "Any"
    if mapped == {"float", "str"}:
        return "Union[float, str]"
    if len(mapped) == 1:
        return mapped.pop()
    return "Any"


def py_name(attr: str, reserved: set = RESERVED) -> str:
    name = attr.replace("-", "_")
    if keyword.iskeyword(name) or name in reserved:
        name += "_"
    return name


# -- model ---------------------------------------------------------------


def components(manifest: dict) -> list[dict]:
    decls = [
        d
        for module in manifest["modules"]
        for d in module.get("declarations", [])
        if d.get("tagName")
    ]
    return sorted(decls, key=lambda d: d["tagName"])


def control_kind(decl: dict) -> tuple[str | None, bool]:
    """(kind, guessed) for a declaration; kind None for plain elements."""
    tag = decl["tagName"]
    if tag in CONTROL_KINDS:
        return CONTROL_KINDS[tag], False
    attrs = {a["name"]: a for a in decl.get("attributes", [])}
    events = {e.get("name") for e in decl.get("events", [])}
    if "name" not in attrs or "change" not in events:
        return None, False
    value_member = next(
        (m for m in decl.get("members", []) if m.get("name") == "value"), {}
    )
    value_type = value_member.get("type") or attrs.get("value", {}).get("type") or {}
    value_type = value_type.get("text", "")
    if "checked" in attrs:
        return "bool", True
    if "[]" in value_type:
        return "list", True
    if value_type.strip() == "number":
        return "number", True
    return "text", True


def clean(text: str | None) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text.replace('"""', "'''").replace("\\", "\\\\")


def attr_params(decl: dict, exclude: set, reserved: set = RESERVED) -> list[dict]:
    params, seen = [], set()
    for a in decl.get("attributes", []):
        name = a.get("name")
        if not name or name in SKIP_ATTRS or name in exclude or name in seen:
            continue
        seen.add(name)
        params.append(
            {
                "attr": name,
                "py": py_name(name, reserved),
                "type": py_type((a.get("type") or {}).get("text")),
                "default": a.get("default"),
                "doc": clean(a.get("description")),
            }
        )
    return params


def docstring(decl: dict, params: list[dict], extra: list[str]) -> str:
    tag = decl["tagName"]
    lines = [clean(decl.get("summary") or decl.get("description")) or f"<{tag}>"]
    lines += ["", f"``<{tag}>``: {decl.get('documentation') or ''}".rstrip()]
    if decl.get("status") == "experimental":
        lines += ["", "Experimental in Web Awesome: its API may change."]
    lines += extra
    if params:
        lines += ["", "Args:"]
        for p in params:
            default = (
                f" Default ``{p['default']}``."
                if p["default"] not in (None, "")
                else ""
            )
            doc = f"{p['doc']}{default}".strip() or p["attr"]
            wrapped = textwrap.wrap(
                f"{p['py']}: {doc}", width=72, subsequent_indent="    "
            )
            lines += ["    " + w for w in wrapped]
    slots = [s.get("name") or "(default)" for s in decl.get("slots", [])]
    if slots:
        lines += ["", 'Slots (give a child ``slot="name"``): ' + ", ".join(slots)]
    body = "\n".join(lines)
    return textwrap.indent(f'"""{body}\n"""', " " * 8).lstrip()


def signature(params: list[dict]) -> str:
    return "".join(
        f"        {p['py']}: Optional[{p['type']}] = None,\n" for p in params
    )


def attr_dict(params: list[dict]) -> str:
    items = "".join(f'                "{p["attr"]}": {p["py"]},\n' for p in params)
    return "{\n" + items + "            }"


# -- code ----------------------------------------------------------------


def method_name(tag: str) -> str:
    return tag.removeprefix("wa-").replace("-", "_")


def raw_method(decl: dict) -> str:
    tag = decl["tagName"]
    params = attr_params(decl, exclude=set(), reserved=RAW_RESERVED)
    has_default_slot = any(not s.get("name") for s in decl.get("slots", []))
    content = (
        "        content: Content = None,\n        /,\n" if has_default_slot else ""
    )
    content_arg = "content" if has_default_slot else "None"
    extra = (
        [
            "",
            "``content`` (text, or a function that renders children) goes in "
            "the default slot. Use the result with ``with`` for more children.",
        ]
        if has_default_slot
        else ["", "Has no default slot: content goes in named slots only."]
    )
    return f'''
    def {method_name(tag)}(
        self,
{content}{"        *," + chr(10) if params else ""}{signature(params)}        **attrs: Any,
    ) -> TagContext:
        {docstring(decl, params, extra)}
        return self._element(
            "{tag}",
            {content_arg},
            {attr_dict(params)},
            attrs,
        )
'''


def control_method(decl: dict, kind: str) -> str:
    tag = decl["tagName"]
    attrs = {a["name"] for a in decl.get("attributes", [])}
    label_attr = "label" in attrs
    params = attr_params(decl, exclude=STATE_ATTRS | {"label"})
    returns = {
        "action": ("bool", "``True`` on the run its click triggers, else ``False``."),
        "bool": ("bool", "Whether it is checked."),
        "number": ("Any", "The number (``int`` or ``float``)."),
        "choice": (
            "Any",
            "The chosen option (the original object), or a list "
            "of them with ``multiple=True``.",
        ),
        "list": ("list", "The list of values."),
        "text": ("str", 'The text (``""`` when empty).'),
    }[kind]
    default = {"action": "False", "bool": "False"}.get(kind, "None")
    positional = "        label: Content = None,\n"
    if kind == "choice":
        positional += "        options: Any = None,\n"
    positional += f"        default_value: Any = {default},\n"
    label_doc = (
        "``label`` is the control's label"
        if label_attr
        else "``label`` is the text inside it (text, or a function that renders it)"
    )
    extra = [
        "",
        f"{label_doc}; ``default_value`` its value before the user "
        "changes it; ``key`` pins its session key.",
    ]
    if kind == "choice":
        extra += [
            "``options`` is a list of values, ``(value, label)`` pairs, "
            "or a ``{value: label}`` dict."
        ]
    extra += ["", f"Returns: {returns[1]}"]
    default_expr = "default_value"
    if tag in ZERO_DEFAULT:
        default_expr = (
            "(default_value if default_value is not None else (min if min is not None else 0))"
            if any(p["py"] == "min" for p in params)
            else "(0 if default_value is None else default_value)"
        )
    option_tag = OPTION_TAGS.get(tag, "wa-option")
    return f'''
    @component_wrapper(tag="{tag}")
    def {method_name(tag)}(
        self,
{positional}        *,
        key: Optional[str] = None,
{signature(params)}        **attrs: Any,
    ) -> {returns[0]}:
        {docstring(decl, params, extra)}
        return self._control(
            "{kind}",
            {attr_dict(params)},
            attrs,
            key=key,
            label=label,
            label_attr={label_attr},
            default_value={default_expr},{
        f"""
            options=options,
            option_tag="{option_tag}","""
        if kind == "choice"
        else ""
    }
        )
'''


def _summary(decl: dict) -> str:
    text = re.sub(r"\s+", " ", (decl.get("summary") or "").strip())
    return text.split(". ")[0].rstrip(".")


def generate(manifest: dict, version: str) -> tuple[str, list[str]]:
    decls = components(manifest)
    raw, controls, table, guessed = [], [], [], []
    for decl in decls:
        tag = decl["tagName"]
        kind, was_guessed = control_kind(decl)
        if was_guessed:
            guessed.append(f"{tag} -> {kind}")
        raw.append(raw_method(decl))
        if kind:
            controls.append(control_method(decl, kind))
        table.append(
            f'    "{tag}": ("{method_name(tag)}", {kind!r}, {_summary(decl)!r}),\n'
        )
    header = f'''# Generated by scripts/generate.py from {NPM_PACKAGE} {version}
# (dist/custom-elements.json). Do not edit: change the generator, or override a
# component in __init__.py, and re-run it.
# ruff: noqa: E501
"""Web Awesome {version} components for HStream (generated)."""

from __future__ import annotations

from typing import Any, Literal, Optional, Union

from hstream import component_wrapper
from hstream.tree import TagContext

from hstream_webawesome._base import Content, WebAwesomeBase

#: tag -> (method name, control kind or None, summary)
COMPONENTS = {{
{"".join(table)}}}


class GeneratedRaw(WebAwesomeBase):
    """Every Web Awesome component as a plain element, without session state.

    ``wa.raw.<name>(...)``. Useful for controls the browser handles alone
    (a button that opens a dialog with ``data_dialog="open my-dialog"``).
    """
'''
    body = "".join(raw)
    body += '''

class GeneratedWebAwesome(GeneratedRaw):
    """``wa`` (``hs.wa``): plain elements plus form controls bound to the session."""
'''
    body += "".join(controls)
    return header + body, guessed


def _ruff(path: Path) -> None:
    """Sort imports and format the output like the rest of the repo."""
    ruff = shutil.which("ruff")
    command = [ruff] if ruff else [sys.executable, "-m", "ruff"]
    try:
        subprocess.run([*command, "check", "--fix", "-q", str(path)], check=False)
        subprocess.run([*command, "format", "-q", str(path)], check=True)
    except (OSError, subprocess.CalledProcessError):
        print("ruff not available: _generated.py left unformatted", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", help="Web Awesome version to download")
    parser.add_argument("--manifest", help="use a local custom-elements.json")
    args = parser.parse_args()
    manifest, version = load_manifest(args)
    code, guessed = generate(manifest, version)
    (PACKAGE / "_generated.py").write_text(code)
    (PACKAGE / "_wa_version.py").write_text(
        f'"""Web Awesome version the components were generated from."""\n\n'
        f'WA_VERSION = "{version}"\n'
    )
    _ruff(PACKAGE / "_generated.py")
    count = len(components(manifest))
    print(f"wrote {count} components for Web Awesome {version}", file=sys.stderr)
    for line in guessed:
        print(
            f"  guessed control kind: {line} (add it to CONTROL_KINDS)", file=sys.stderr
        )


if __name__ == "__main__":
    main()
