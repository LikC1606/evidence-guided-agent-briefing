# Current T3 Strict Results

Use this file as the entry point for the current paper-facing AISB/NLPCC T3 GPT-5.5 matched-ablation result.

## Primary Result Files

- Strict summary: `t3_gpt55_resource_bounded_v2_matched.md`
- Row-level CSV: `t3_gpt55_resource_bounded_v2_matched.csv`
- Pair-level CSV: `t3_gpt55_resource_bounded_v2_pairs.csv`
- Machine-readable package: `t3_gpt55_resource_bounded_v2_matched.json`

## Inclusion Rule

The current strict cohort includes only seed4, seed5, and seed6 matched runs with:

- Arms: `no_brief`, `free_text_brief`, `verified_policy_brief`
- Model: GPT-5.5
- Benchmark: AISB/NLPCC T3 public-dev
- Validation: parent evaluator, parent strict validator, and `py_compile`
- Isolation: no-brief has no EGAB/RCTS read; free-text first reads `free_text_brief.md`; verified-policy first reads `agent_brief.md` then `policy_ir.json`

## Exclusion Rule

Do not use earlier mixed or aborted T3 summaries for paper-facing endpoint claims. In particular, exclude:

- `invalid_attempts/t3_proxy_pilot_gpt55_rbv2of_seed4_aborted_20260603T062151Z`

## Paper-Facing Boundary

The current endpoint evidence is descriptive, not a robust superiority result. The safe claim is that briefing artifacts affect route selection and improve auditability/traceability; endpoint superiority is inconclusive under `n=3`.
