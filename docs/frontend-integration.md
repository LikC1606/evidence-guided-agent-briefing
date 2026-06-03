# Frontend Integration

EGAB can emit state files that a frontend or dashboard can consume directly.

## State Files

- Quest-level entry: `frontend/literature_index.json`
- Artifact mirror: `artifacts/literature_frontend_index.json`
- Task-level state: `frontend/literature_ui_state.json`

These files summarize search state, review state, agent context, DeepScientist handoff, MCP / GeAR / Beaver / PaperVizAgent branch artifacts, and available UI actions.

## Refresh Commands

Refresh one task:

```bash
scripts/generate_frontend_state.py <task_root> --quest-root <quest_root> --overwrite
```

Refresh the full quest index:

```bash
scripts/generate_frontend_index.py <quest_root> --refresh --overwrite
```

Render a local static preview:

```bash
scripts/render_frontend_preview.py <quest_root> --refresh --overwrite
```

`start_deepscientist_literature_quest.py` and `export_deepscientist_bundle.py` refresh task state and quest index automatically.

## Action Runner

Run a frontend action:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> <action_id> --overwrite
```

Examples:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> open_review_brief --stdout
scripts/run_frontend_action.py <quest_root> <task_slug> compile_agent_context --overwrite
scripts/run_frontend_action.py <quest_root> <task_slug> route_downstream --overwrite
```

If `literature_status.md` is not marked `reviewed`, or if brief/decision files still contain placeholders such as `<pending>`, generated `agent_context.md` is marked `blocked_until_reviewed`. The frontend may display it but should not route it downstream.

The `route_downstream` action only writes `deepscientist/ds_route_request.json`, quest handoff, and artifact records. It does not mutate `.ds/runtime_state.json`.

## Unified API

Prefer the unified API instead of directly composing internal script commands:

```bash
scripts/literature_frontend_api.py list <quest_root> --refresh
scripts/literature_frontend_api.py get <quest_root> <task_slug>
scripts/literature_frontend_api.py action <quest_root> <task_slug> <action_id> --overwrite
scripts/literature_frontend_api.py preview <quest_root> --overwrite
```

## TypeScript Client

The TypeScript frontend starter package is under:

- `frontend_client/index.ts`
- `frontend_client/types.ts`
- `frontend_client/literatureApiClient.ts`
- `frontend_client/useLiteratureWorkspace.ts`
- `frontend_client/LiteratureDashboard.example.tsx`
- `frontend_client/LiteratureTaskWorkspace.example.tsx`

## HTTP Bridge

Reference implementation:

- `frontend_bridge/literature_http_bridge.py`
- `frontend_bridge/setup_bridge_venv.sh`
- `frontend_bridge/requirements.txt`
- `frontend_bridge/README.md`

Start:

```bash
frontend_bridge/setup_bridge_venv.sh
export LITERATURE_BRIDGE_ALLOWED_ROOTS=/path/to/quests
frontend_bridge/start_literature_bridge.sh
```

Smoke test / stop:

```bash
frontend_bridge/smoke_http_bridge.sh
frontend_bridge/stop_literature_bridge.sh
```
