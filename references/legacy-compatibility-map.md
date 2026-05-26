# Legacy Compatibility Map

This skill now treats `agent_brief.md` as the primary downstream brief.
The following legacy paths remain supported for compatibility only:

- `literature_review_brief.md` → legacy review surface, archived to `legacy_compat/` when the canonical memo exists
- `reviewed_memo_v2.md` → reviewed memo input for brief compilation
- `memo_for_review.md` → human/proxy review surface
- `agent_brief_v2.md` → legacy agent-brief compatibility file, archived to `legacy_compat/` when `agent_brief.md` exists
- `agent_context.md` → legacy DeepScientist routing surface compiled from `agent_brief.md`

Recommended canonical flow:

1. `project_context.md`
2. `task_context.json`
3. `memo_for_review.md`
4. `reviewed_memo_v2.md`
5. `agent_brief.md`
6. `agent_context.md` only if a downstream surface still requires it

