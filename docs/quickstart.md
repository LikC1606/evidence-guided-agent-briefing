# EGAB Quickstart

This is the shortest safe path for a collaborator to use Evidence-Guided Agent Briefing on a new research-agent task.

## 0. Optional Public Mirror Clone

If GitHub public downloads are unstable, use the mirror helper only for public repositories:

```bash
scripts/public_clone_mirror.sh --dry-run https://github.com/openai/codex.git /tmp/codex
scripts/public_clone_mirror.sh https://github.com/openai/codex.git /tmp/codex
```

Do not use mirrors for private repositories, authenticated URLs, tokens, or push/write operations. Private EGAB repository sync should use official GitHub or `gh api`.

## 1. Install and Check

Run from the EGAB repository root:

```bash
python -m pip install -e .
egab doctor
egab self-test
```

For development checks, use:

```bash
make check
```

## 2. Create a Clean Task Root

Use one clean EGAB artifact directory per task, seed group, or ablation condition:

```bash
egab init literature/task-bootstrap/demo-task \
  --objective "Improve a benchmark under a fixed budget." \
  --decision "Choose evidence-grounded route priors." \
  --benchmark "Benchmark and protocol name" \
  --metric "Primary metric and direction" \
  --budget "Round, token, time, or GPU budget"
```

Do not place hidden labels, evaluator internals, current control/treatment endpoint results, or stale winning routes into the task root.

## 3. Generate Evidence and Memo

Run the default briefing pipeline against the downstream project repository:

```bash
scripts/run_default_briefing_pipeline.py literature/task-bootstrap/demo-task \
  --project-root /path/to/downstream/project \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

Expected pre-review artifacts:

- `project_context.md`
- `task_context.json`
- `search_plan.md`
- `retrieval/raw_results.jsonl`
- `retrieval/retrieval_summary.json`
- `retrieval/nonpaper_sources/nonpaper_sources.json`
- `memo_for_review.md`

## 4. Review the Memo

Open `memo_for_review.md` and revise it before downstream use.

Allowed review modes:

- human review: a collaborator edits the memo directly;
- proxy review: a model proposes edits and the run is reported as GPT proxy review, not independent human validation.

The reviewed file should be saved as `reviewed_memo_v2.md`. Remove weak claims, irrelevant sources, unsupported route priorities, and any information that would leak current ablation results.

## 5. Compile the Agent Brief

After review, compile and verify the downstream-facing artifacts:

```bash
scripts/update_literature_status.py literature/task-bootstrap/demo-task \
  --review-status reviewed \
  --agent-context-status pending \
  --agent-context-freshness stale

scripts/compile_reviewed_memo_to_brief.py literature/task-bootstrap/demo-task --overwrite
scripts/verify_policy_ir_artifacts.py literature/task-bootstrap/demo-task
```

Expected post-review artifacts:

- `reviewed_memo_v2.md`
- `policy_ir.json`
- `agent_brief.md`
- `literature_status.md`

The downstream agent should read `agent_brief.md`. It should guide route priors and risk controls while leaving the agent free to optimize.

## 6. Run Matched Ablations

For treatment runs, mount or paste `agent_brief.md` before the downstream agent starts.

For control runs, do not expose `agent_brief.md`, `policy_ir.json`, searched evidence, memo files, or EGAB internal artifacts.

For paper-facing comparisons, use matched seeds and equal budget across control and treatment. If seeds, budget, model, evaluator, or edit surface differ, mark the result as exploratory.

Record for each run:

- run id;
- seed;
- arm: control or treatment;
- model and backend;
- benchmark and metric;
- budget;
- allowed edit surface;
- `agent_brief.md` path or hash for treatment only.

## 7. Audit Results Before Claims

After runs finish, audit route behavior and valid-run inclusion:

```bash
scripts/analyze_route_trajectory.py /path/to/control_run /path/to/treatment_run \
  --output-dir /path/to/analysis \
  --policy-ir literature/task-bootstrap/demo-task/policy_ir.json

scripts/curate_valid_runs.py \
  --input-csv /path/to/integrated_run_summary.csv \
  --output-dir /path/to/curation \
  --table-name main \
  --allowed-root run_root_name \
  --arms CONTROL,EGAB \
  --claim-tier primary_matched \
  --policy-required-arms EGAB
```

Paper-facing claims should be based on valid matched runs only. Report exclusions, failed runs, proxy review status, and whether the endpoint evidence supports the claim.
