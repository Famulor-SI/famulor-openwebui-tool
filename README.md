# Famulor Tool for Open WebUI

<img src="assets/logo.png" alt="Famulor" width="64" />

Use [Famulor](https://www.famulor.io) from any chat in [Open WebUI](https://openwebui.com). Famulor is AgentOS: One AI agent. Every channel. (AI native business agents for customer communication; voice is one channel of several.) This tool covers the voice side through the Famulor public API v1.
The tool talks to the Famulor public API v1 (`https://app.famulor.io/api/v1`) with your own API key.

## Start with a read-only check

[Install the tool](#installation), set your API key in Valves, and enable the tool for a model. Then ask: **“List my Famulor assistants.”** This checks the connection without making a phone call. Keep outbound actions for an explicitly authorized test.

## Functions

| Function | Endpoint | Type |
| --- | --- | --- |
| `list_assistants(limit)` | `GET /assistants` | read-only |
| `list_campaigns(limit)` | `GET /campaigns` | read-only |
| `list_calls(limit)` | `GET /calls` | read-only |
| `get_call(call_id)` | `GET /calls/{id}` | read-only |
| `make_outbound_call(assistant_id, phone_number, variables)` | `POST /calls` | **action: places a real phone call and uses credits** |
| `add_lead_to_campaign(campaign_id, phone_number, name, email, custom_fields)` | `POST /campaigns/{id}/leads` | **action: a running campaign may call the lead** |

Phone numbers must be E.164 (for example `+4915123456789`). Call variable keys must match `^[a-z][a-z0-9_]{0,63}$`.
List results are trimmed to the useful fields, and long transcripts are shortened so they fit into the model context.

## Installation

### Paste the tool file
1. In Open WebUI, go to **Workspace → Tools → + (Create)**.
2. Paste the content of [`famulor_tool.py`](famulor_tool.py), set the name to `Famulor`, and click **Save**.

### Configure
1. In Famulor, create an API key under **Settings → API & MCP** (it starts with `fam_`).
2. In Open WebUI, open **Workspace → Tools → Famulor → Valves** (gear icon) and set:
   - `api_key`: your Famulor API key
   - `base_url`: leave the default `https://app.famulor.io/api/v1`
   - `timeout_seconds`: optional, default 30
3. Enable the tool for a model (**Workspace → Models → Edit → Tools**) or per chat with the **+** button in the message input.
   For reliable tool use, set **Function Calling** to *Native* in the model's advanced parameters if your model supports it.

### Example prompts
- "Which Famulor assistants do I have?"
- "Show my last 10 calls and summarize the failed ones."
- "Get the transcript of call `<call id>`."
- "Call +4915123456789 with assistant `<assistant id>` and pass customer_name=Max." (this places a real call)

## Safety
- `make_outbound_call` and `add_lead_to_campaign` are labelled as actions in their docstrings so the model asks for them only on an explicit request. Only enable the tool for users who may place calls.
- The API key is stored only in the tool valves. It is never returned in tool output or error messages.
- Errors come back as `{"error": "..."}` with a readable message (401 invalid key, 404 not found, 422 validation, 429 rate limit, timeouts).

## Development

```bash
python3 -m venv venv-test
venv-test/bin/pip install -r requirements-dev.txt
venv-test/bin/python -m pytest -q            # unit + Open WebUI compatibility tests
FAMULOR_TEST_API_KEY=fam_... venv-test/bin/python -m pytest -q tests/test_live.py   # optional, read-only
```

The live tests only call read endpoints. They never place calls.

## Links

- Famulor app: [app.famulor.io](https://app.famulor.io), website: [www.famulor.io](https://www.famulor.io), API docs: [docs.famulor.io](https://docs.famulor.io)
- More from Famulor: [Famulor-Skill](https://github.com/Famulor-SI/Famulor-Skill), [Famulor-MCP](https://github.com/Famulor-SI/Famulor-MCP), [famulor-python](https://github.com/Famulor-SI/famulor-python) (`pip install famulor`)

## License

MIT, see [LICENSE](LICENSE).
