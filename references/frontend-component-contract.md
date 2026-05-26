# Frontend Component Contract

This contract describes how a DeepScientist frontend can render `evidence-guided-agent-briefing` without parsing unstable chat logs or depending on hidden runtime state.

## Entrypoints

Quest-level entrypoint:

- `<quest_root>/frontend/literature_index.json`

Task-level entrypoint:

- `<quest_root>/literature/task-bootstrap/<task_slug>/frontend/literature_ui_state.json`

The frontend should read the quest index first, render cards, then load a task state only when the user opens a specific literature task.

## Quest Literature Dashboard

Render one dashboard per quest.

Primary input:

- `frontend/literature_index.json`

Recommended components:

- `LiteratureSummaryBar`
  - reads `aggregate.task_count`
  - reads `aggregate.by_status`
  - reads `aggregate.by_profile`
  - reads `aggregate.agent_context_stale`
- `LiteratureTaskCardList`
  - iterates over `tasks[]`
- `LiteratureTaskCard`
  - shows `task_slug`
  - shows `status`
  - shows `profile`
  - shows `recommended_next_skill`
  - shows stale badge from `agent_context_stale`
  - opens `frontend_state`
- `LiteratureIndexErrors`
  - shows `errors[]` only when non-empty

Status badges:

- `not_started`: gray
- `search_in_progress`: blue
- `human_brief_ready`: amber
- `under_human_review`: purple
- `agent_context_ready`: green
- `ready_for_downstream_stage`: strong green

## Task Workspace

Render one task workspace after a card is opened.

Primary input:

- `frontend/literature_ui_state.json`

Recommended layout:

- `SearchPane`
- `ReviewPane`
- `AgentPane`
- `FigurePane`
- `ActionBar`

### SearchPane

Read:

- `panes.search.search_plan`
- `panes.search.search_log`
- `panes.search.paper_map`
- `panes.search.shortlist`
- `panes.search.mcp_source_plan`
- `panes.search.beaver_query_plan`
- `panes.search.gear_retrieval_plan`

Render existing files as links or embedded Markdown previews.
Show missing files as inactive rows, not errors.

### ReviewPane

Read:

- `panes.review.literature_review_brief`
- `panes.review.human_review_decisions`
- `panes.review.paper_notes_dir`
- `panes.review.source_docs_dir`
- `panes.review.parsed_docs_dir`

The editable human surface is `literature_review_brief.md`.
The frontend may provide an editor, but Markdown remains the source of truth.

### AgentPane

Read:

- `panes.agent.agent_context`
- `panes.agent.literature_status`
- `panes.agent.profile_recommendation`
- `panes.agent.deepscientist_handoff`
- `panes.agent.deepscientist_next_actions`

Show a stale warning when `freshness.agent_context_stale` is true.
Do not route downstream without showing stale status.

### FigurePane

Read:

- `panes.figures.figure_intents`
- `panes.figures.papervizagent_handoff`
- `panes.figures.figure_status`

This pane is optional unless the task has a figure-oriented profile or figure artifacts exist.

## Actions

Task state exposes `actions[]`.

Each action has:

- `id`
- `label`
- `enabled`
- optional `command_hint`

The frontend should prefer invoking `scripts/run_frontend_action.py` instead of executing `command_hint` directly.
The command hint is for transparency and manual fallback.

Recommended invocation:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> <action_id> --overwrite
```

Action result JSON should be treated as the authoritative immediate response for UI toasts.
After an action completes, reload:

1. `frontend/literature_index.json`
2. the selected task's `frontend/literature_ui_state.json`


## Agent Context Compile Action

Use `compile_agent_context` after the human brief and decisions have been edited.

Invocation through the runner:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> compile_agent_context --overwrite
```

Direct invocation:

```bash
scripts/compile_agent_context.py <task_root> --quest-root <quest_root> --overwrite
```

The compiler writes:

- `agent_context.md`
- `agent_context.compile_manifest.json`
- refreshed `frontend/literature_ui_state.json`
- refreshed quest `frontend/literature_index.json` when `--quest-root` is supplied

Safety behavior:

- If `literature_status.md` does not mark review status as `reviewed`, the compiled context is marked `Downstream use: blocked_until_reviewed`.
- If source placeholders remain, the compiled context is also blocked.
- Blocked contexts are visible in the UI but should not be treated as downstream-ready.
- To make it downstream-ready, remove placeholders and mark `Review status: reviewed`, then compile again.


## Downstream Route Action

Use `route_downstream` only after task state is `ready_for_downstream_stage`.

Invocation through the runner:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> route_downstream --overwrite
```

Direct invocation:

```bash
scripts/route_downstream.py <quest_root> <task_root> --overwrite
```

The route action writes:

- `deepscientist/ds_route_request.json`
- `<quest_root>/handoffs/literature-route-<task_slug>-to-<skill>.md`
- `<quest_root>/artifacts/literature_routes/<route_id>.json`
- an `_index.jsonl` artifact entry

Safety behavior:

- It refuses to run unless `agent_context.md` is downstream-ready.
- It refuses to run unless `frontend/literature_ui_state.json` reports `ready_for_downstream_stage`.
- It never mutates `.ds/runtime_state.json` or `.ds/research_state.json`.
- The generated route request is pending until a human or DeepScientist runtime accepts it.

## File opening

All file paths inside task state panes are relative to the task root.
All task roots inside the quest index are relative to the quest root.

A frontend should resolve paths as follows:

- quest index `task_root` -> `<quest_root>/<task_root>`
- task state pane `path` -> `<task_root>/<path>`

## Mutation rules

Allowed frontend writes:

- edit `literature_review_brief.md`
- edit `human_review_decisions.md`
- write user annotations next to review files if needed

Frontend should not directly mutate:

- `agent_context.md` unless running the compile action
- `deepscientist/ds_*` files unless running export actions
- `frontend/*.json` except by running state/index refresh scripts
- `.ds/runtime_state.json` or `.ds/research_state.json`

## Minimal implementation path

1. Render `frontend/literature_index.json` as cards.
2. Open a card and render links from `frontend/literature_ui_state.json`.
3. Add Markdown edit support for `literature_review_brief.md` and `human_review_decisions.md`.
4. Invoke `run_frontend_action.py` for refresh/export/routing actions.
5. Add richer panes for MCP, GeAR, Beaver, and figures.
