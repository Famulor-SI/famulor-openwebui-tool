"""Checks that mimic how Open WebUI loads a Tools file (without installing open-webui)."""

import importlib.util
import inspect
import os
import re
from typing import get_type_hints

from pydantic import BaseModel, create_model

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "famulor_tool.py")
EXPECTED = {
    "list_assistants",
    "list_campaigns",
    "list_calls",
    "get_call",
    "make_outbound_call",
    "add_lead_to_campaign",
}


def load_like_openwebui():
    # Open WebUI execs the source as a module named tool_<id> and takes the `Tools` class.
    src = open(PATH, encoding="utf-8").read()
    spec = importlib.util.spec_from_loader("tool_famulor", loader=None)
    mod = importlib.util.module_from_spec(spec)
    exec(src, mod.__dict__)
    return src, mod


def frontmatter(src):
    m = re.match(r'^\s*"""(.*?)"""', src, re.S)
    assert m, "module docstring frontmatter missing"
    fm = {}
    for line in m.group(1).strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip().lower()] = v.strip()
    return fm


def test_frontmatter():
    src, _ = load_like_openwebui()
    fm = frontmatter(src)
    for k in (
        "title",
        "author",
        "author_url",
        "version",
        "license",
        "description",
        "requirements",
    ):
        assert fm.get(k), k
    assert fm["author"] == "famulor"
    assert fm["author_url"] == "https://www.famulor.io"
    assert fm["license"] == "MIT"
    assert fm["icon_url"] == "https://www.famulor.io/images/famulor-fav.png"


def test_instantiate_and_valves_schema():
    _, mod = load_like_openwebui()
    t = mod.Tools()
    assert issubclass(mod.Tools.Valves, BaseModel)
    schema = mod.Tools.Valves.model_json_schema()
    assert {"api_key", "base_url", "timeout_seconds"} <= set(schema["properties"])
    assert (
        schema["properties"]["base_url"]["default"] == "https://app.famulor.io/api/v1"
    )
    assert schema["properties"]["api_key"]["default"] == ""
    # Open WebUI re-creates valves from stored JSON
    t.valves = mod.Tools.Valves(
        **{"api_key": "fam_x", "base_url": "https://app.famulor.io/api/v1"}
    )
    assert t.valves.timeout_seconds == 30


def public_methods(obj):
    return {
        n
        for n, f in inspect.getmembers(obj, predicate=inspect.ismethod)
        if not n.startswith("_")
    }


def test_exposed_methods_exactly_tools():
    _, mod = load_like_openwebui()
    t = mod.Tools()
    assert public_methods(t) == EXPECTED
    # also guard against older loaders that only skip dunder names
    callables = {
        n
        for n in dir(t)
        if callable(getattr(t, n))
        and not n.startswith("__")
        and not inspect.isclass(getattr(t, n))
    }
    assert callables == EXPECTED


def test_signatures_and_docstrings_build_specs():
    _, mod = load_like_openwebui()
    t = mod.Tools()
    for name in EXPECTED:
        fn = getattr(t, name)
        doc = inspect.getdoc(fn)
        assert doc and len(doc.splitlines()[0]) > 10, name
        hints = get_type_hints(fn)
        assert hints.get("return") is str, name
        sig = inspect.signature(fn)
        fields = {}
        for p in sig.parameters.values():
            assert p.name in hints, f"{name}.{p.name} missing type hint"
            assert f":param {p.name}:" in doc, f"{name}.{p.name} missing :param doc"
            default = ... if p.default is inspect.Parameter.empty else p.default
            fields[p.name] = (hints[p.name], default)
        model = create_model(name, **fields)
        model.model_json_schema()  # must be JSON-schema serialisable (tool spec)


def test_actions_flagged():
    _, mod = load_like_openwebui()
    doc = inspect.getdoc(mod.Tools.make_outbound_call)
    assert doc.startswith("ACTION:") and "REAL" in doc and "credits" in doc
    assert inspect.getdoc(mod.Tools.add_lead_to_campaign).startswith("ACTION:")
    for n in ("list_assistants", "list_campaigns", "list_calls", "get_call"):
        assert "read-only" in inspect.getdoc(getattr(mod.Tools, n))
