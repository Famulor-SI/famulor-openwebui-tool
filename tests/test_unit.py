import json

import pytest
import requests
import responses

import famulor_tool
from famulor_tool import Tools

BASE = "https://app.famulor.io/api/v1"
KEY = "fam_unit_test_secret_key_123"
A_ID = "1b2c3d4e-0000-4000-8000-000000000030"
C_ID = "c1b2c3d4-0000-4000-8000-000000000010"
CAMP_ID = "a1b2c3d4-0000-4000-8000-000000000020"


@pytest.fixture
def tool():
    t = Tools()
    t.valves = Tools.Valves(api_key=KEY)
    return t


def page(items, total=None):
    return {
        "data": items,
        "meta": {
            "pagination": {
                "limit": 50,
                "offset": 0,
                "total": total if total is not None else len(items),
            }
        },
    }


@responses.activate
def test_list_assistants_ok(tool):
    responses.get(
        f"{BASE}/assistants",
        json=page(
            [
                {
                    "id": A_ID,
                    "name": "Sales",
                    "is_active": True,
                    "system_prompt": "secret prompt",
                }
            ],
            17,
        ),
    )
    out = json.loads(tool.list_assistants(limit=5))
    assert out["count"] == 1 and out["total"] == 17
    assert out["items"][0] == {"id": A_ID, "name": "Sales", "is_active": True}
    req = responses.calls[0].request
    assert req.headers["Authorization"] == f"Bearer {KEY}"
    assert "limit=5" in req.url and "offset=0" in req.url


@responses.activate
def test_list_limit_clamped(tool):
    responses.get(f"{BASE}/calls", json=page([]))
    tool.list_calls(limit=10_000)
    assert "limit=100" in responses.calls[0].request.url
    tool.list_calls(limit=0)
    assert "limit=1" in responses.calls[1].request.url


@responses.activate
def test_list_campaigns_ok(tool):
    responses.get(
        f"{BASE}/campaigns",
        json=page(
            [{"id": CAMP_ID, "name": "Q4", "status": "running", "sequence": [1, 2]}]
        ),
    )
    out = json.loads(tool.list_campaigns())
    assert out["items"][0] == {"id": CAMP_ID, "name": "Q4", "status": "running"}


@responses.activate
def test_list_calls_ok(tool):
    responses.get(
        f"{BASE}/calls",
        json=page(
            [
                {
                    "id": C_ID,
                    "status": "completed",
                    "duration_sec": 42,
                    "transcript": "x" * 50,
                }
            ],
            247,
        ),
    )
    out = json.loads(tool.list_calls(limit=2))
    assert out["total"] == 247
    assert out["items"][0] == {"id": C_ID, "status": "completed", "duration_sec": 42}
    assert "limit=2" in responses.calls[0].request.url


@responses.activate
def test_get_call_ok_and_truncates(tool):
    responses.get(
        f"{BASE}/calls/{C_ID}",
        json={
            "data": {
                "id": C_ID,
                "status": "completed",
                "summary": "ok",
                "transcript": [{"role": "a"}],
                "transcript_display": "y" * 20000,
                "billing": {"x": 1},
            }
        },
    )
    out = json.loads(tool.get_call(C_ID))
    assert out["id"] == C_ID and out["summary"] == "ok"
    assert "billing" not in out
    assert out["transcript"] == '[{"role": "a"}]'
    assert out["transcript_display"].endswith("[truncated]")
    assert len(out["transcript_display"]) < 13000


def test_get_call_invalid_id(tool):
    out = json.loads(tool.get_call("not-a-uuid"))
    assert "UUID" in out["error"]


@responses.activate
def test_get_call_404(tool):
    responses.get(
        f"{BASE}/calls/{C_ID}",
        status=404,
        json={"error": {"code": "not_found", "message": "Call not found"}},
    )
    out = json.loads(tool.get_call(C_ID))
    assert "404" in out["error"] and "Call not found" in out["error"]


@responses.activate
def test_401_message_has_no_key(tool):
    responses.get(
        f"{BASE}/assistants",
        status=401,
        json={"error": {"code": "unauthorized", "message": f"Invalid API key {KEY}"}},
    )
    raw = tool.list_assistants()
    out = json.loads(raw)
    assert "401" in out["error"] and "api_key" in out["error"]
    assert KEY not in raw


@responses.activate
def test_timeout(tool):
    responses.get(f"{BASE}/campaigns", body=requests.Timeout("slow"))
    out = json.loads(tool.list_campaigns())
    assert "timed out" in out["error"]


@responses.activate
def test_connection_error(tool):
    responses.get(f"{BASE}/calls", body=requests.ConnectionError(f"boom {KEY}"))
    raw = tool.list_calls()
    assert "Could not reach" in json.loads(raw)["error"] and KEY not in raw


@responses.activate
@pytest.mark.parametrize(
    "status,needle",
    [
        (403, "403"),
        (422, "422"),
        (429, "rate limit"),
        (500, "server error"),
        (418, "418"),
    ],
)
def test_other_errors(tool, status, needle):
    responses.get(f"{BASE}/assistants", status=status, body="not json")
    assert needle in json.loads(tool.list_assistants())["error"]


@responses.activate
def test_non_json_response(tool):
    responses.get(f"{BASE}/assistants", status=200, body="<html>")
    assert "non-JSON" in json.loads(tool.list_assistants())["error"]


def test_missing_key():
    t = Tools()
    out = json.loads(t.list_assistants())
    assert "missing" in out["error"]


@responses.activate
def test_custom_base_url(tool):
    tool.valves.base_url = "https://example.test/api/v1/"
    responses.get("https://example.test/api/v1/assistants", json=page([]))
    json.loads(tool.list_assistants())
    assert responses.calls[0].request.url.startswith(
        "https://example.test/api/v1/assistants?"
    )


@responses.activate
def test_make_outbound_call_ok(tool):
    responses.post(
        f"{BASE}/calls", status=201, json={"data": {"id": C_ID, "status": "queued"}}
    )
    out = json.loads(
        tool.make_outbound_call(
            A_ID, "0049 151 2345-6789", {"customer_name": "Max", "empty": ""}
        )
    )
    assert out == {"id": C_ID, "status": "queued"}
    body = json.loads(responses.calls[0].request.body)
    assert body == {
        "assistant_id": A_ID,
        "to_number": "+4915123456789",
        "variables": {"customer_name": "Max"},
    }


@responses.activate
def test_make_outbound_call_variables_as_json_string(tool):
    responses.post(f"{BASE}/calls", json={"data": {"id": C_ID}})
    tool.make_outbound_call(A_ID, "+4915123456789", '{"lead_score": 3}')
    assert json.loads(responses.calls[0].request.body)["variables"] == {"lead_score": 3}


@pytest.mark.parametrize(
    "args,needle",
    [
        (("bad", "+4915123456789", None), "assistant_id"),
        ((A_ID, "015123456789", None), "E.164"),
        ((A_ID, "+4915123456789", {"Bad-Key": "x"}), "Variable key"),
        ((A_ID, "+4915123456789", {"ok": {"nested": 1}}), "text, a number"),
        ((A_ID, "+4915123456789", {"ok": "x" * 2001}), "2000"),
        ((A_ID, "+4915123456789", "not json"), "JSON object"),
        ((A_ID, "+4915123456789", [1, 2]), "object"),
    ],
)
@responses.activate
def test_make_outbound_call_validation_no_request(tool, args, needle):
    out = json.loads(tool.make_outbound_call(*args))
    assert needle in out["error"]
    assert len(responses.calls) == 0


@responses.activate
def test_make_outbound_call_422(tool):
    responses.post(
        f"{BASE}/calls",
        status=422,
        json={"error": {"code": "validation_error", "message": "Insufficient credits"}},
    )
    out = json.loads(tool.make_outbound_call(A_ID, "+4915123456789"))
    assert "422" in out["error"] and "Insufficient credits" in out["error"]


@responses.activate
def test_add_lead_to_campaign_ok(tool):
    responses.post(
        f"{BASE}/campaigns/{CAMP_ID}/leads", status=201, json={"data": {"id": "lead-1"}}
    )
    out = json.loads(
        tool.add_lead_to_campaign(
            CAMP_ID,
            "+4915123456789",
            name=" Max ",
            email="m@example.com",
            custom_fields={"plz": "87435"},
        )
    )
    assert out == {"id": "lead-1"}
    body = json.loads(responses.calls[0].request.body)
    assert body == {
        "phone": "+4915123456789",
        "name": "Max",
        "email": "m@example.com",
        "custom_fields": {"plz": "87435"},
    }


def test_add_lead_invalid(tool):
    assert (
        "campaign_id"
        in json.loads(tool.add_lead_to_campaign("x", "+4915123456789"))["error"]
    )
    assert "E.164" in json.loads(tool.add_lead_to_campaign(CAMP_ID, "abc"))["error"]


def test_scrub():
    assert famulor_tool._scrub("key fam_abcDEF123-x end") == "key fam_*** end"
