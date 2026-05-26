# Frontend API Contract

This document defines the stable CLI-shaped API adapter for a DeepScientist frontend.

Use this adapter instead of calling internal scripts directly from UI code.

## Entrypoint

```bash
scripts/literature_frontend_api.py <command> ...
```

All successful responses are JSON envelopes:

```json
{
  "schema_version": 1,
  "kind": "literature_frontend_api_response",
  "generated_at": "...",
  "command": "list|get|action|preview",
  "status": "ok",
  "quest_root": "...",
  "payload": {}
}
```

All adapter-level failures also return JSON with `status: error` when possible.

## Commands

### `list`

Refresh and return the quest-level literature index.

```bash
scripts/literature_frontend_api.py list <quest_root> --refresh
```

Payload:

- `index_path`
- `index`

The `index` field is the parsed content of `frontend/literature_index.json`.

### `get`

Refresh and return one task-level frontend state.

```bash
scripts/literature_frontend_api.py get <quest_root> <task_slug> --refresh-index
```

Payload:

- `task_slug`
- `state_path`
- `state`

The `state` field is the parsed content of `frontend/literature_ui_state.json`.

### `action`

Run a frontend action through the stable action runner.

```bash
scripts/literature_frontend_api.py action <quest_root> <task_slug> <action_id> --overwrite
```

Payload:

- `task_slug`
- `action_id`
- `result_path`
- `result`
- `state_path`
- `state`
- `index_path`
- `index`

Supported action IDs are defined by `scripts/run_frontend_action.py`.
The frontend should show `payload.result.detail` for immediate user feedback.

### `preview`

Render the static HTML diagnostic preview and return its path.

```bash
scripts/literature_frontend_api.py preview <quest_root> --overwrite
```

Payload:

- `preview_path`
- `preview_exists`
- `index_path`
- `index`

## Frontend integration pattern

Recommended flow:

1. Call `list <quest_root> --refresh` when opening a quest.
2. Render task cards from `payload.index.tasks[]`.
3. Call `get <quest_root> <task_slug>` when opening a task.
4. Render panes from `payload.state.panes`.
5. Call `action <quest_root> <task_slug> <action_id> --overwrite` for buttons.
6. Replace local state from `payload.state` and index from `payload.index`.

## Error handling

When an action is blocked, the adapter returns:

```json
{
  "status": "error",
  "error": "Route blocked: ..."
}
```

The frontend should display this as a non-destructive toast or callout.
Do not retry destructive actions automatically.

## Security and mutation boundaries

The API adapter may write files under:

- `<quest_root>/frontend/`
- `<quest_root>/artifacts/`
- `<quest_root>/handoffs/`
- `<quest_root>/literature/task-bootstrap/<task_slug>/frontend/`
- `<quest_root>/literature/task-bootstrap/<task_slug>/deepscientist/`
- `<quest_root>/literature/task-bootstrap/<task_slug>/agent_context.md`
- `<quest_root>/literature/task-bootstrap/<task_slug>/agent_context.compile_manifest.json`

The adapter must not directly mutate:

- `.ds/runtime_state.json`
- `.ds/research_state.json`
- hidden database-only state

Route actions create pending route requests only.

## TypeScript client kit

A portable client kit is available at:

- `frontend_client/types.ts`
- `frontend_client/literatureApiClient.ts`
- `frontend_client/useLiteratureWorkspace.ts`
- `frontend_client/LiteratureDashboard.example.tsx`
- `frontend_client/LiteratureTaskWorkspace.example.tsx`

Use it as the starting point for a real DeepScientist web or desktop frontend.
