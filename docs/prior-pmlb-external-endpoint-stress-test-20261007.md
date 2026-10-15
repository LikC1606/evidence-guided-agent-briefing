# PMLBmini external endpoint stress test

This note records a bounded external-domain stress test for the prior-material
arms. It is an audit and descriptive analysis of saved artifacts, not a new
model-call campaign. The purpose is to test whether the compact result pattern
survives a small tabular benchmark adapter while preserving the endpoint and
protocol boundaries.

## Design and endpoint

The two historical campaigns, `pilot-matrix-v2` and
`pilot-matrix-v3-belief-loop`, use the same three selected datasets
(`parity5`, `clean1`, and `analcatdata_lawsuit`), three outer folds, and three
agent seeds. Each campaign therefore has 27 matched blocks and three arms:
`NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`. The reported
endpoint is the saved sealed outer-test ROC-AUC. Public selection scores are
not substituted for this endpoint, and missing endpoints are not imputed.

The block keys and split hashes are identical across campaigns (27/27). This
supports a structural comparison of the two runs, but it does not make them
independent datasets. Candidate and endpoint identity agrees across campaigns
for 14/27 `NO_BRIEF`, 11/27 `FREE_TEXT_BRIEF`, and 13/27
`VERIFIED_POLICY_BRIEF` blocks.

## Protocol audit

| campaign | expected blocks | observed | endpoint arms | protocol-qualified blocks | model mismatches | execution-status issue |
|---|---:|---:|---:|---:|---:|---|
| `pilot-matrix-v2` | 27 | 27 | 81 | 23 | 8/81 | stale status (`16 completed`, `1 failed`) |
| `pilot-matrix-v3-belief-loop` | 27 | 27 | 81 | 27 | 0/81 | none |

The v2 endpoint files are numerically complete, but eight arm-level
post-run audits report `gpt-5.6-sol` while the registered campaign model is
`gpt-5.6-luna`. Its `matrix_execution_status.json` also reports an incomplete
run despite 27 saved block summaries. V2 is therefore retained as an
artifact-complete descriptive stress test, not as fully protocol-qualified
confirmatory evidence. V3 passes the endpoint, candidate, budget, model, and
immutable-file checks for all 81 arms.

## Endpoint results

The table reports means over the nine saved blocks per dataset (27 in `ALL`).
The paired contrast uses the same block key and reports mean endpoint
difference plus wins/ties/losses (W/T/L). These are descriptive counts, not
significance tests. The machine-readable source is
`paper/analysis/results/top_tier_existing_pmlb_audit/external_stress_summary.json`.

| campaign | dataset | blocks | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | Verified−NO (W/T/L) | Verified−FREE (W/T/L) |
|---|---|---:|---:|---:|---:|---:|---:|
| v2 | analcatdata_lawsuit | 9 | 0.980494 | 0.993341 | 0.992467 | +0.011973 (8/1/0) | −0.000873 (2/3/4) |
| v2 | clean1 | 9 | 0.997889 | 0.998926 | 0.998926 | +0.001038 (4/4/1) | 0.000000 (3/3/3) |
| v2 | parity5 | 9 | 0.197778 | 0.206667 | 0.206667 | +0.008889 (2/7/0) | 0.000000 (0/9/0) |
| v2 | ALL | 27 | 0.725387 | 0.732978 | 0.732687 | +0.007300 (14/12/1) | −0.000291 (5/15/7) |
| v3 | analcatdata_lawsuit | 9 | 0.980005 | 0.989199 | 0.992118 | +0.012114 (8/1/0) | +0.002919 (6/1/2) |
| v3 | clean1 | 9 | 0.998551 | 0.998900 | 0.998980 | +0.000429 (2/4/3) | +0.000081 (2/6/1) |
| v3 | parity5 | 9 | 0.197778 | 0.197778 | 0.206667 | +0.008889 (2/7/0) | +0.008889 (2/7/0) |
| v3 | ALL | 27 | 0.725444 | 0.728626 | 0.732588 | +0.007144 (12/12/3) | +0.003963 (10/14/3) |

The endpoint pattern is consistent with a small, task-dependent effect. The
verified policy arm is above `NO_BRIEF` in both runs by about 0.007 ROC-AUC,
but its advantage over free text is absent in v2 and modest in v3. Most of the
positive difference comes from `analcatdata_lawsuit` and the low-scoring
`parity5` task; `clean1` is close to a ceiling. The result therefore does not
identify a general EGAB improvement or a universal value of structured prior
material.

## Interpretation boundary

The two campaigns share block and split structure and are retained as separate
protocol runs. They must not be pooled into a single 54-block treatment effect,
and the table does not justify a p-value or a claim over the full PMLB suite.
The v2 model mismatch further limits causal interpretation. The stress test is
useful as an external consistency check: it shows that a verified policy can
match or slightly exceed free text in one complete run, while also showing how
small the margin is and how strongly it depends on task identity. It does not
validate a prior selector, an autonomous EGAB system, or transfer beyond this
three-dataset adapter.

## Zero-call reconstruction

From the repository root:

```sh
python paper/analysis/audit_pmlb_matched_blocks.py \
  --repo-root . \
  --output paper/analysis/results/top_tier_existing_pmlb_audit
python paper/analysis/summarize_pmlb_external_stress_test.py
```

The audit and summary read saved manifests, endpoint files, candidate hashes,
split hashes, and post-run audits. They make no model calls, fits, candidate
executions, or endpoint openings.
