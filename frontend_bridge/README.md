# Evidence-Guided Agent Briefing HTTP Bridge

This folder contains a small FastAPI bridge for web frontends that cannot call local Python scripts directly.

The bridge exposes:

```http
POST /api/evidence-guided-agent-briefing
GET /health
```

It delegates to:

```bash
scripts/literature_frontend_api.py <command> ...
```

without using a shell.

## Install runtime dependencies

The module can be imported and self-tested without FastAPI installed, but running the server requires FastAPI and Uvicorn. Prefer the bridge-local venv:

```bash
frontend_bridge/setup_bridge_venv.sh
```

This creates `frontend_bridge/.venv`, installs `frontend_bridge/requirements.txt`, and runs `literature_http_bridge.py --self-test`. The start and smoke scripts automatically prefer this venv when it exists.

Manual install is also possible if your project already manages Python dependencies:

```bash
python3 -m pip install -r frontend_bridge/requirements.txt
```

## Start server

```bash
export LITERATURE_BRIDGE_ALLOWED_ROOTS=/path/to/quests
export LITERATURE_BRIDGE_TIMEOUT=120
python3 frontend_bridge/literature_http_bridge.py --host 127.0.0.1 --port 8765
```

Then configure the TypeScript client with:

```ts
const client = new LiteratureApiClient({
  transport: createFetchTransport('http://127.0.0.1:8765/api/evidence-guided-agent-briefing'),
});
```


## Helper scripts

Copy the example env if you want persistent local settings:

```bash
cp frontend_bridge/literature_bridge.env.example frontend_bridge/literature_bridge.env
```

Start the bridge:

```bash
frontend_bridge/start_literature_bridge.sh
```

Stop the bridge:

```bash
frontend_bridge/stop_literature_bridge.sh
```

Run a real HTTP smoke test:

```bash
frontend_bridge/setup_bridge_venv.sh
frontend_bridge/smoke_http_bridge.sh
```

The smoke script creates a temporary quest, starts the bridge on `127.0.0.1:8876`, calls `/health`, calls `POST /api/evidence-guided-agent-briefing`, verifies root rejection, and stops the bridge. If FastAPI or Uvicorn is not installed, it falls back to `--self-test` and prints a skip message.

## Request body

```json
{
  "command": "list",
  "args": ["/path/to/quests/<quest_id>", "--refresh"]
}
```

Allowed commands:

- `list`
- `get`
- `action`
- `preview`

## Security boundaries

The bridge enforces:

- command allowlist only
- no shell execution
- `quest_root` must be under `LITERATURE_BRIDGE_ALLOWED_ROOTS`
- bounded timeout through `LITERATURE_BRIDGE_TIMEOUT`
- JSON-only response envelope

Default allowed root:

```text
/path/to/quests
```

Set multiple roots with `:` on Linux:

```bash
export LITERATURE_BRIDGE_ALLOWED_ROOTS=/path/to/quests:/tmp/dev-quests
```

## Self-test

```bash
python3 frontend_bridge/literature_http_bridge.py --self-test
```

This checks path validation and API script discovery without starting a server.

## Error responses

Blocked or failed requests return the same API envelope shape with `status: error`:

```json
{
  "schema_version": 1,
  "kind": "literature_frontend_api_response",
  "command": "action",
  "status": "error",
  "quest_root": "...",
  "error": "Route blocked: ..."
}
```

The frontend should show this as a non-destructive callout.
