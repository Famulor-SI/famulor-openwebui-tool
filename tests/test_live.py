"""Live, READ-ONLY checks against the Famulor API. Never places calls or writes data.

Runs only when FAMULOR_TEST_API_KEY is set. Prints counts only, never the key or payloads.
"""

import json
import os

import pytest

from famulor_tool import Tools

KEY = os.environ.get("FAMULOR_TEST_API_KEY", "").strip()
pytestmark = pytest.mark.skipif(not KEY, reason="FAMULOR_TEST_API_KEY not set")


@pytest.fixture(scope="module")
def tool():
    t = Tools()
    t.valves = Tools.Valves(api_key=KEY)
    return t


def _ok(raw):
    assert KEY not in raw
    out = json.loads(raw)
    assert "error" not in out, out.get("error")
    return out


def test_live_read_only(tool, capsys):
    a = _ok(tool.list_assistants(limit=100))
    c = _ok(tool.list_campaigns(limit=100))
    calls = _ok(tool.list_calls(limit=5))
    assert calls["items"], "no calls to test get_call with"
    detail = _ok(tool.get_call(calls["items"][0]["id"]))
    assert detail["id"] == calls["items"][0]["id"]
    with capsys.disabled():
        print(
            f"\nLIVE: {a['total']} assistants, {c['total']} campaigns, "
            f"{calls['total']} calls (fetched {calls['count']}), get_call ok "
            f"(fields={len(detail)})"
        )


def test_live_invalid_key_401():
    t = Tools()
    t.valves = Tools.Valves(api_key="fam_invalid_key_for_test")
    out = json.loads(t.list_assistants(limit=1))
    assert "401" in out["error"]


def test_live_unknown_call_404(tool):
    out = json.loads(tool.get_call("00000000-0000-4000-8000-000000000000"))
    assert "404" in out["error"]
