"""
title: Famulor
author: famulor
author_url: https://www.famulor.io
funding_url: https://www.famulor.io
icon_url: https://www.famulor.io/images/famulor-fav.png
version: 0.1.0
license: MIT
description: Famulor (AgentOS) in Open WebUI, voice channel. List assistants, campaigns and calls, read call details (summary, transcript) and, on explicit request, start an outbound call or add a lead to a campaign via the Famulor public API v1.
requirements: requests
"""

import json
import re
from typing import Any, Dict, List, Optional

import requests
from pydantic import BaseModel, Field

DEFAULT_BASE_URL = "https://app.famulor.io/api/v1"
MAX_LIMIT = 100

_E164 = re.compile(r"^\+[1-9]\d{1,14}$")
_UUID = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I
)
_VAR_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_KEY_LIKE = re.compile(r"fam_[A-Za-z0-9_\-]+")

_ASSISTANT_FIELDS = (
    "id",
    "name",
    "is_active",
    "mode",
    "primary_language",
    "outbound_phone_number_id",
    "created_at",
    "updated_at",
)
_CAMPAIGN_FIELDS = (
    "id",
    "name",
    "status",
    "assistant_id",
    "channel",
    "concurrency",
    "scheduled_start_at",
    "started_at",
    "completed_at",
    "created_at",
)
_CALL_LIST_FIELDS = (
    "id",
    "status",
    "direction",
    "assistant_id",
    "lead_id",
    "from_number",
    "to_number",
    "duration_sec",
    "started_at",
    "ended_at",
    "success",
    "sentiment",
    "summary",
    "created_at",
)
_CALL_DETAIL_FIELDS = _CALL_LIST_FIELDS + (
    "answered_at",
    "engagement_outcome",
    "analysis",
    "evaluation",
    "transcript_display",
    "transcript",
    "recording_url",
    "metadata",
)
_MAX_TRANSCRIPT_CHARS = 12000


class FamulorError(Exception):
    """User-facing error without secrets."""


def _pick(item: Any, fields: tuple) -> Any:
    if not isinstance(item, dict):
        return item
    return {k: item.get(k) for k in fields if k in item}


def _scrub(text: str) -> str:
    return _KEY_LIKE.sub("fam_***", text or "")


# ---------------------------------------------------------------- helpers (module level so Open WebUI does not expose them as tools)
def _request(
    valves: Any,
    method: str,
    path: str,
    params: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
) -> Any:
    key = (valves.api_key or "").strip()
    if not key:
        raise FamulorError(
            "Famulor API key is missing. Set it in the tool valves (Workspace -> Tools -> Famulor -> Valves)."
        )
    url = (valves.base_url or DEFAULT_BASE_URL).rstrip("/") + path
    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "famulor-openwebui-tool/0.1.0",
    }
    try:
        resp = requests.request(
            method,
            url,
            headers=headers,
            params=params,
            json=body,
            timeout=valves.timeout_seconds,
        )
    except requests.Timeout:
        raise FamulorError(
            f"Famulor API timed out after {valves.timeout_seconds}s. Please try again."
        )
    except requests.RequestException as exc:
        raise FamulorError(f"Could not reach the Famulor API ({type(exc).__name__}).")

    if resp.status_code >= 400:
        raise FamulorError(_http_error(resp))
    if resp.status_code == 204 or not resp.content:
        return None
    try:
        payload = resp.json()
    except ValueError:
        raise FamulorError("Famulor API returned a non-JSON response.")
    return payload


def _http_error(resp: "requests.Response") -> str:
    detail = ""
    try:
        err = resp.json().get("error", {})
        if isinstance(err, dict):
            detail = err.get("message") or err.get("code") or ""
        elif isinstance(err, str):
            detail = err
    except Exception:
        detail = ""
    detail = _scrub(str(detail))[:300]
    code = resp.status_code
    if code == 401:
        msg = "Famulor API key is invalid or expired (401). Check the api_key valve."
    elif code == 403:
        msg = "The Famulor API key has no permission for this action (403)."
    elif code == 404:
        msg = "Not found (404). Check the ID."
    elif code == 422:
        msg = "Famulor rejected the input (422)."
    elif code == 429:
        msg = "Famulor rate limit reached (429). Please wait and try again."
    elif code >= 500:
        msg = f"Famulor server error ({code}). Please try again later."
    else:
        msg = f"Famulor API error ({code})."
    return f"{msg} {detail}".strip() if detail else msg


def _ok(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _fail(exc: Exception) -> str:
    return json.dumps({"error": _scrub(str(exc))}, ensure_ascii=False)


def _limit(limit: Any) -> int:
    try:
        n = int(limit)
    except (TypeError, ValueError):
        n = 20
    return max(1, min(MAX_LIMIT, n))


def _list(valves: Any, path: str, limit: int, fields: tuple) -> Dict[str, Any]:
    payload = _request(
        valves, "GET", path, params={"limit": _limit(limit), "offset": 0}
    )
    items = payload.get("data", []) if isinstance(payload, dict) else payload
    items = items if isinstance(items, list) else []
    total = None
    if isinstance(payload, dict):
        total = (payload.get("meta") or {}).get("pagination", {}).get("total")
    return {
        "count": len(items),
        "total": total if total is not None else len(items),
        "items": [_pick(i, fields) for i in items],
    }


# ------------------------------------------------------------ validation
def _uuid(value: Any, label: str) -> str:
    v = value.strip() if isinstance(value, str) else ""
    if not _UUID.match(v):
        raise FamulorError(f"{label} must be a UUID.")
    return v


def _e164(value: Any) -> str:
    v = re.sub(r"[\s\-()/]", "", value) if isinstance(value, str) else ""
    if v.startswith("00"):
        v = "+" + v[2:]
    if not _E164.match(v):
        raise FamulorError("phone_number must be in E.164 format, e.g. +4915123456789.")
    return v


def _variables(variables: Any) -> Optional[Dict[str, Any]]:
    if variables in (None, "", {}):
        return None
    if isinstance(variables, str):
        try:
            variables = json.loads(variables)
        except ValueError:
            raise FamulorError("variables must be a JSON object.")
    if not isinstance(variables, dict):
        raise FamulorError("variables must be an object.")
    out: Dict[str, Any] = {}
    for k, v in variables.items():
        if not isinstance(k, str) or not _VAR_KEY.match(k):
            raise FamulorError(
                f'Variable key "{k}" must start with a lowercase letter and contain only lowercase letters, digits and underscores (max 64).'
            )
        if v is None or v == "":
            continue
        if not isinstance(v, (str, int, float, bool)):
            raise FamulorError(f'Variable "{k}" must be text, a number or true/false.')
        if isinstance(v, str) and len(v) > 2000:
            raise FamulorError(f'Variable "{k}" exceeds 2000 characters.')
        out[k] = v
    return out or None


class Tools:
    class Valves(BaseModel):
        api_key: str = Field(
            default="",
            description="Famulor API key (starts with fam_). Create it in Famulor under Settings -> API & MCP.",
        )
        base_url: str = Field(
            default=DEFAULT_BASE_URL,
            description="Famulor public API base URL.",
        )
        timeout_seconds: int = Field(
            default=30, ge=1, le=120, description="HTTP timeout in seconds."
        )

    def __init__(self):
        self.valves = self.Valves()

    # ------------------------------------------------------------- read tools
    def list_assistants(self, limit: int = 50) -> str:
        """
        List the Famulor AI voice assistants of the workspace (read-only).
        Use this to find an assistant_id before starting an outbound call.
        :param limit: Maximum number of assistants to return (1-100, default 50).
        :return: JSON with count, total and items (id, name, is_active, mode, language).
        """
        try:
            return _ok(_list(self.valves, "/assistants", limit, _ASSISTANT_FIELDS))
        except Exception as exc:
            return _fail(exc)

    def list_campaigns(self, limit: int = 50) -> str:
        """
        List the Famulor outbound calling campaigns of the workspace (read-only).
        :param limit: Maximum number of campaigns to return (1-100, default 50).
        :return: JSON with count, total and items (id, name, status, assistant_id, dates).
        """
        try:
            return _ok(_list(self.valves, "/campaigns", limit, _CAMPAIGN_FIELDS))
        except Exception as exc:
            return _fail(exc)

    def list_calls(self, limit: int = 20) -> str:
        """
        List the most recent Famulor calls (read-only).
        :param limit: Maximum number of calls to return (1-100, default 20).
        :return: JSON with count, total and items (id, status, direction, numbers, duration, summary).
        """
        try:
            return _ok(_list(self.valves, "/calls", limit, _CALL_LIST_FIELDS))
        except Exception as exc:
            return _fail(exc)

    def get_call(self, call_id: str) -> str:
        """
        Get the details of one Famulor call: status, summary, analysis and transcript (read-only).
        :param call_id: The call UUID, e.g. from list_calls.
        :return: JSON with the call details.
        """
        try:
            cid = (call_id or "").strip()
            if not _UUID.match(cid):
                raise FamulorError("call_id must be a UUID.")
            payload = _request(self.valves, "GET", f"/calls/{cid}")
            data = (
                payload.get("data", payload) if isinstance(payload, dict) else payload
            )
            call = _pick(data, _CALL_DETAIL_FIELDS)
            if isinstance(call, dict):
                for k in ("transcript_display", "transcript"):
                    v = call.get(k)
                    if v is not None and not isinstance(v, str):
                        v = json.dumps(v, ensure_ascii=False, default=str)
                    if isinstance(v, str) and len(v) > _MAX_TRANSCRIPT_CHARS:
                        v = v[:_MAX_TRANSCRIPT_CHARS] + " ... [truncated]"
                    if k in call:
                        call[k] = v
            return _ok(call)
        except Exception as exc:
            return _fail(exc)

    # ----------------------------------------------------------- action tools
    def make_outbound_call(
        self,
        assistant_id: str,
        phone_number: str,
        variables: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        ACTION: Start a REAL outbound phone call with a Famulor AI assistant.
        This immediately dials the given number and consumes Famulor credits.
        Only call this when the user explicitly asked to place this call and confirmed number and assistant.
        :param assistant_id: UUID of the assistant that should make the call (see list_assistants).
        :param phone_number: Destination in E.164 format, e.g. +4915123456789.
        :param variables: Optional per-call variables for the assistant, e.g. {"customer_name": "Max"}. Keys: lowercase letters, digits, underscores.
        :return: JSON with the created call (id, status). Use get_call with the id to follow up.
        """
        try:
            body = {
                "assistant_id": _uuid(assistant_id, "assistant_id"),
                "to_number": _e164(phone_number),
            }
            vars_ = _variables(variables)
            if vars_:
                body["variables"] = vars_
            payload = _request(self.valves, "POST", "/calls", body=body)
            data = (
                payload.get("data", payload) if isinstance(payload, dict) else payload
            )
            return _ok(data)
        except Exception as exc:
            return _fail(exc)

    def add_lead_to_campaign(
        self,
        campaign_id: str,
        phone_number: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        custom_fields: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        ACTION: Add a lead to a Famulor campaign. If the campaign is running, the lead may be called automatically (consumes credits).
        Only call this when the user explicitly asked for it.
        :param campaign_id: UUID of the campaign (see list_campaigns).
        :param phone_number: Lead phone number in E.164 format, e.g. +4915123456789.
        :param name: Optional contact name.
        :param email: Optional contact email.
        :param custom_fields: Optional key/value data available to the assistant.
        :return: JSON with the created lead.
        """
        try:
            cid = _uuid(campaign_id, "campaign_id")
            body: Dict[str, Any] = {"phone": _e164(phone_number)}
            if name and name.strip():
                body["name"] = name.strip()
            if email and email.strip():
                body["email"] = email.strip()
            if custom_fields:
                if not isinstance(custom_fields, dict):
                    raise FamulorError("custom_fields must be an object.")
                body["custom_fields"] = custom_fields
            payload = _request(
                self.valves, "POST", f"/campaigns/{cid}/leads", body=body
            )
            data = (
                payload.get("data", payload) if isinstance(payload, dict) else payload
            )
            return _ok(data)
        except Exception as exc:
            return _fail(exc)
