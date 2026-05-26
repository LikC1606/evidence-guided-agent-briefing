# Frontend Integration

This document defines how `evidence-guided-agent-briefing` should appear in the DeepScientist front end.

Keep the integration artifact-first.
Do not assume a heavyweight central workflow scheduler.
The UI should infer the current evidence-guided-agent-briefing state from durable files plus timestamps, and expose explicit user actions for the important transitions.

## Frontend goal

The front end should make three things easy:

- inspect search breadth and evidence quality
- edit the human-facing literature brief
- compile the edited brief into an agent-facing context for downstream stages

## Recommended UI surfaces

Use a three-pane layout when possible:

### 1. Search pane

Show:

- search rounds
- query changes
- coverage buckets
- anchor papers
- retained, watchlist, and rejected counts
- freshness of the last search pass

Primary files:

- `search_plan.md`
- `search_log.md`
- `paper_map.md`
- `shortlist.md`

### 2. Review pane

Show:

- editable `literature_review_brief.md`
- paper notes quick links
- open questions for human review
- explicit review status

Primary files:

- `literature_review_brief.md`
- `paper_notes/`
- `human_review_decisions.md`

### 3. Agent pane

Show:

- compiled `agent_context.md`
- compile status
- stale or fresh badge
- downstream route recommendation

Primary files:

- `agent_context.md`
- `literature_status.md`

## Artifact-first UI state model

Do not treat this as a globally authoritative runtime state machine.
Treat it as a local evidence-guided-agent-briefing state inferred from artifacts.

Recommended UI states:

- `not_started`
- `search_in_progress`
- `human_brief_ready`
- `under_human_review`
- `agent_context_stale`
- `agent_context_ready`
- `ready_for_downstream_stage`

## State inference rules

Infer states from artifact presence and freshness:

- `not_started`
  - no `search_plan.md`
- `search_in_progress`
  - `search_plan.md` exists, but `literature_review_brief.md` does not
- `human_brief_ready`
  - `literature_review_brief.md` exists and review status is `unreviewed`
- `under_human_review`
  - `human_review_decisions.md` exists and review status is `in_review`
- `agent_context_stale`
  - `agent_context.md` missing
  - or `human_review_decisions.md` newer than `agent_context.md`
  - or `literature_review_brief.md` newer than `agent_context.md`
- `agent_context_ready`
  - `agent_context.md` exists and is newer than the editable review artifacts
- `ready_for_downstream_stage`
  - `agent_context_ready` plus human review status marked `reviewed`

## Recommended user actions

Use explicit buttons instead of hidden auto-routing:

- `Run Search Pass`
- `Continue Search`
- `Open Brief for Review`
- `Mark Review In Progress`
- `Save Review Decisions`
- `Compile for Agent`
- `Recompile Agent Context`
- `Accept and Route to Baseline`
- `Reopen Literature Search`

## Action semantics

### `Run Search Pass`

- creates or updates search artifacts
- should end with a new `literature_review_brief.md` when the pass is decision-useful

### `Save Review Decisions`

- writes `human_review_decisions.md`
- updates `literature_status.md`
- should mark `agent_context` as stale

### `Compile for Agent`

- reads:
  - `literature_review_brief.md`
  - `human_review_decisions.md`
  - retained `paper_notes/`
- writes:
  - `agent_context.md`
  - `literature_status.md`


### `Compile Agent Context`

The frontend should call:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> compile_agent_context --overwrite
```

This action converts the reviewed human brief and human decisions into `agent_context.md`. If the review status is not `reviewed` or placeholders remain, the generated context is intentionally blocked for downstream routing.


### `Route to Next DeepScientist Skill`

The frontend should call:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> route_downstream --overwrite
```

This creates an artifact-first route request and handoff. It does not directly mutate DeepScientist runtime state. The UI should display the generated request as pending acceptance.

### `Accept and Route to Baseline`

- should not mutate literature evidence
- should only:
  - mark the evidence-guided agent briefing as approved
  - recommend the next anchor such as `baseline` or `experiment`

## Interaction contract with runtime

When notable milestones happen, use `artifact.interact(...)` so the frontend and connectors stay synchronized.

Suggested milestones:

- search pass completed
- human brief ready for review
- review decisions saved
- agent context compiled
- evidence-guided agent briefing accepted for downstream use

Use concise milestone summaries that mention:

- current state
- what changed
- what action is now available

## Downstream consumption

The frontend should surface `agent_context.md` to later stages as a recommended context artifact, not as a hard lock.
Later stages such as `baseline`, `idea`, and `experiment` should be able to:

- open the current `agent_context.md`
- inspect key papers
- see whether the context is stale

## Important design constraint

DeepScientist currently reconstructs workflow and Canvas from durable outputs and events.
Do not build this feature in a way that depends on a hidden database-only literature state.
The visible files should remain the main source of truth.


## Quest-level frontend index

For a real frontend, use the quest-level index as the first read:

- `frontend/literature_index.json`
- mirrored copy: `artifacts/literature_frontend_index.json`

Generate or refresh it with:

```bash
scripts/generate_frontend_index.py <quest_root> --refresh --overwrite
```

The index scans `literature/task-bootstrap/*/frontend/literature_ui_state.json`, summarizes every literature task, and aggregates counts by status and profile. Use it for the Quest sidebar, Canvas cards, badges, and routing prompts. Open the task-level `frontend/literature_ui_state.json` only after the user selects a specific literature task.

Recommended frontend read order:

1. Read `<quest_root>/frontend/literature_index.json`.
2. Render one card per `tasks[]` entry.
3. When a card is opened, read that task's `frontend_state`.
4. Open Markdown artifacts from the task state panes.
5. After any action writes files, refresh the task state and then the quest index.

## Machine-readable frontend projection

Every literature task should expose one stable UI projection:

- `frontend/literature_ui_state.json`

Generate or refresh it with:

```bash
scripts/generate_frontend_state.py <task_root> --quest-root <quest_root> --overwrite
```

The projection is intentionally redundant: it summarizes status, profile, freshness, pane file refs, artifact counts, and enabled actions so the frontend does not need to parse every Markdown file. Markdown remains the source of truth; the JSON is a render cache.

Minimum fields for the frontend:

- `status`: one of the inferred UI states such as `human_brief_ready`, `agent_context_ready`, or `ready_for_downstream_stage`
- `profile`: selected execution profile such as `minimal-public-search`, `public-mcp-rich`, or `multi-hop-verification`
- `recommended_next_skill`: downstream DeepScientist skill inferred from the handoff
- `freshness.agent_context_stale`: whether the editable review artifacts are newer than `agent_context.md`
- `panes.search`, `panes.review`, `panes.agent`, `panes.figures`: file references with existence, size, mtime, and placeholder flags
- `actions`: explicit UI actions and optional command hints

Do not make the frontend mutate hidden state when a user clicks an action. The action should edit or regenerate the durable files, then refresh `frontend/literature_ui_state.json`.

## Local preview and action runner

Use the static preview to validate the frontend contract without a web app checkout:

```bash
scripts/render_frontend_preview.py <quest_root> --refresh --overwrite
```

This writes:

- `frontend/literature_preview.html`

Use the action runner as the frontend-safe command adapter:

```bash
scripts/run_frontend_action.py <quest_root> <task_slug> <action_id> --overwrite
```

The runner writes `frontend/last_action_result.json`, refreshes task state, and refreshes the quest index. Production frontends should invoke the runner or equivalent backend API instead of executing raw `command_hint` strings.

## Unified frontend API adapter

Production frontends should prefer the unified adapter:

```bash
scripts/literature_frontend_api.py list <quest_root> --refresh
scripts/literature_frontend_api.py get <quest_root> <task_slug>
scripts/literature_frontend_api.py action <quest_root> <task_slug> <action_id> --overwrite
scripts/literature_frontend_api.py preview <quest_root> --overwrite
```

See `references/frontend-api-contract.md` for response envelopes and error handling.
