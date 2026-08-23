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
The historical controller implementation is preserved at commit `b4321dd`;
running the same input against the current v2 controller intentionally uses the
new full-budget policy instead.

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
falsifies early patience stopping as a default endpoint policy: `patience=2`
can terminate before a useful delayed intervention. The defensible claim from
this block is therefore mechanism-level only; the current controller responds
by using the full matched budget.

Do not use this block to claim a positive endpoint effect. This failure motivated
the current full-budget controller: patience and execution-state rollback were
removed, while the best candidate is still retained for final output. The next
paper-facing study should keep budgets fixed and test whether feedback improves
`best@budget`, actions-to-threshold, and incumbent AUC. Add at least one
non-tabular task and multiple seeds before making a general claim.
