# Ablation Workflow

This note records the legacy literature-ablation workflow and how it relates to the current three-arm EGAB experiment contract.

## Legacy Literature A/B

The older A/B workflow compares:

- `no_literature`: downstream agent runs normally without EGAB artifacts.
- `with_literature`: EGAB runs first, then compiles `agent_context.md` for downstream routing.

Create a scaffold:

```bash
scripts/create_literature_ablation.py <ablation_root> \
  --objective "<same task objective>" \
  --decision "<same decision target>" \
  --constraints "<shared constraints>" \
  --budget "<shared budget>" \
  --profile auto \
  --start-treatment
```

After filling each case's `evaluation/metrics.json`, aggregate cases:

```bash
scripts/aggregate_literature_ablation.py <case_root_1> <case_root_2> <case_root_3> \
  --output-dir <summary_dir> \
  --overwrite
```

Or scan a parent directory:

```bash
scripts/aggregate_literature_ablation.py <ablation_parent_dir> \
  --glob "*" \
  --output-dir <summary_dir> \
  --overwrite
```

## Current Paper-Facing Three-Arm Contract

For current paper-facing experiments, prefer the auditable three-arm structure:

- `NO_BRIEF`: downstream agent receives no EGAB artifacts.
- `FREE_TEXT_BRIEF`: downstream agent receives prose evidence only.
- `VERIFIED_POLICY_BRIEF`: downstream agent receives `agent_brief.md` and `policy_ir.json`.

Use `egab protocol`, `egab pipeline-gate`, `egab curate --require-arm-artifact-contract`, `egab process-metrics`, `egab endpoint-metrics`, `egab compare`, and `egab report` for the reproducible package.

## Optional Diagnostic Arms

When the paper needs mechanism evidence beyond the core comparison, generate diagnostic arms:

```bash
egab protocol <task_root> --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY --overwrite
egab arm-artifacts <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

- `IRRELEVANT_BRIEF`: a plausible but task-irrelevant negative-control brief.
- `SEARCH_ONLY`: retained evidence summaries without memo review, `agent_brief.md`, or `policy_ir.json`.

These arms should be reported as diagnostic, not as replacements for the core matched three-arm contract.

## References

- Detailed legacy protocol: `references/ablation-protocol.md`
- Multi-task metric design: `references/ablation-metrics.md`
- Current collaborator path: `docs/quickstart.md`
