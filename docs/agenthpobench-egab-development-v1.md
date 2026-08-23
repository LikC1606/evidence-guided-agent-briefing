# EGAB AgentHPOBench Development v1

This is a mechanism and wiring study for the lightweight EGAB controller. It is
not a confirmatory benchmark result and must not be presented as a general
endpoint improvement.

## Frozen setup

- AgentHPOBench checkout: `/workspace/external/agenthpobench`
- Adapter tasks: `tabmini_molecular_biology_promoters_auc`
- Development seeds: `1011`, `1012`, `1013`
- Provider: Codex `gpt-5.6-sol`, medium reasoning effort
- Budget: three interventions after a baseline evaluation
- Arms: `Base`, `EGAB`, `No-reflection`
- Same task evaluator, seed, action space, model, and retry behavior within a
  seed; the Codex proposer receives only public benchmark state

The exact input is
`examples/minimal/agenthpobench_tabmini_codex_development_input.json` and the
raw output is ignored under
`artifacts/egab-agenthpobench-tabmini-codex-development-v1/`.

## Results

| Arm | Mean best AUC | SD | Mean actions | Mean wasted actions |
| --- | ---: | ---: | ---: | ---: |
| Base | 0.909307 | 0.018578 | 3.00 | 2.67 |
| EGAB | 0.895299 | 0.027280 | 2.00 | 2.00 |
| No-reflection | 0.895299 | 0.027280 | 2.00 | 2.00 |

Per-seed EGAB versus Base best-score deltas were `-0.042023`, `0`, and `0` for
seeds `1011`, `1012`, and `1013`. EGAB stopped after two non-improving trials in
all three seeds, saving one benchmark action per seed. On seed `1011`, Base's
third action changed the model family to `forest` and improved the incumbent;
the EGAB patience stop ended before that recovery. The other two seeds tied.

## Interpretation

The block validates the intended closed loop: legal Codex proposals, public
history handoff, incumbent retention, and measurable action savings. It also
falsifies the stronger current stopping choice as a default endpoint policy:
`patience=2` can terminate before a useful delayed intervention. The defensible
claim is therefore mechanism-level only: EGAB can reduce search actions, while
the quality/efficiency tradeoff depends on a pre-registered stopping policy.

Do not use this block to claim a positive endpoint effect. Before a paper-facing
study, freeze a small patience sensitivity (`1`, `2`, and `3` or an equivalent
quality target), keep all other fields fixed, and report the paired frontier of
best score versus actions consumed. Add at least one non-tabular task and
multiple seeds only after this stopping policy is selected without looking at
holdout endpoints.
