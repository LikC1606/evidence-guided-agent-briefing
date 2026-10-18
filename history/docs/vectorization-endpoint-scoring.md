# Vectorization Sealed Endpoint Scoring

## Scope

This procedure evaluates the final candidates from the completed four-arm
vectorization public search. It is deliberately separate from
`prior-vectorization-autoresearch`: the search process accepts no verifier
path and cannot open the endpoint.

The current analysis contract is a post-public-search, pre-endpoint addendum.
It was frozen before any sealed endpoint report was produced, but it is not a
pristine pre-search registration. Results therefore support a descriptive
within-task endpoint contrast only. They cannot establish broad scientific-
agent generalization or replace a multi-task confirmation.

## Frozen Inputs

The scorer binds:

- `search_complete.json` and its frozen search hash;
- all public-search artifacts through `artifact_manifest.json`;
- every final `solution.py` through its run-summary hash;
- the materialization manifest;
- verifier `evaluate.py`, `config.json`, and `environment_lock.json`;
- `configs/vectorization_endpoint_analysis_contract.json`.

The tracked analysis contract freezes:

- primary contrast: `ADAPTIVE_PRIOR - STATIC_CARDS`;
- endpoint: correctness-gated geometric mean of median runtimes;
- direction: lower is better;
- practical relative improvement: 5%;
- harm relative increase: 5%;
- two-sided alpha: 0.05;
- minimum valid matched blocks: 20 of 24;
- bootstrap samples: 10,000;
- claim scope: `within_task_endpoint_descriptive`.

## Audit Without Opening

Run the audit first. It reads all frozen artifacts but never invokes the
verifier endpoint:

```bash
egab prior-vectorization-autoresearch-score \
  --search-root artifacts/vectorization-autoresearch-confirmatory-v1-20260810 \
  --materialized-root artifacts/prior-confirmatory-candidates/mlagentbench-vectorization-v1 \
  --output-root artifacts/vectorization-endpoint-audit-v1-20260810 \
  --audit-only
```

The command must report `ready=true`, 96 final candidates, 288 completed
proposals, 96 completed arms, and a complete artifact-manifest audit. An audit
does not modify the search root and does not create `endpoint_opened.json`.

## Open Once

Use a fresh, disjoint output root. The explicit `--open` flag and matching
analysis contract are both required:

```bash
egab prior-vectorization-autoresearch-score \
  --search-root artifacts/vectorization-autoresearch-confirmatory-v1-20260810 \
  --materialized-root artifacts/prior-confirmatory-candidates/mlagentbench-vectorization-v1 \
  --output-root artifacts/vectorization-endpoint-confirmatory-v1-20260810 \
  --analysis-contract configs/vectorization_endpoint_analysis_contract.json \
  --open
```

The evaluator runs in the frozen 24-repeat arm order. Each candidate is
rechecked for correctness before timing. Failed correctness, timeout, invalid
output, and evaluator errors remain explicit observations. A matched block is
excluded from a comparison when either required endpoint is invalid; the raw
failed observations remain in the released audit.

The command writes:

- `endpoint_audit.json`;
- 96 raw reports under `endpoint_reports/`;
- `endpoint_observations.json`;
- `endpoint_analysis.json`;
- `endpoint_manifest.json`;
- `endpoint_opened.json` only after every endpoint attempt completes.

It never modifies `search_complete.json`, the public-search manifest, or any
arm workspace.

## Analysis

For every matched repeat, the scorer computes:

- endpoint-seconds difference;
- relative runtime difference;
- log runtime ratio;
- win/tie/loss counts;
- deterministic bootstrap interval for the mean relative difference;
- exact paired sign test.

The primary result compares adaptive versus static cards. Secondary contrasts
compare static cards with evidence prose, evidence prose with native, and
adaptive prior with native.

`ENDPOINT_IMPROVEMENT` requires at least 20 valid blocks, a mean relative
improvement of at least 5%, a sign-test p-value at most 0.05, and no block in
which static cards are faster. `ENDPOINT_HARM` uses the symmetric rule. All
other complete results are `NO_CLEAR_ENDPOINT_EFFECT`; fewer than 20 valid
blocks are `INSUFFICIENT_VALID_BLOCKS`.

These conservative labels are within-task decisions, not cross-task claims.

## Next Scientific Gate

After scoring, preserve the output root and its manifest unchanged. Use the
result only to decide whether the mechanism is ready for a new, prospectively
registered multi-task study. Do not rewrite the current cards and rerun against
the same sealed endpoint as confirmatory evidence.

The top-conference experiment still requires at least six independent tasks,
multiple scientific task families, task-level inference, negative-transfer
stress tests, mechanism ablations, and a held-out model or task-family
replication.
