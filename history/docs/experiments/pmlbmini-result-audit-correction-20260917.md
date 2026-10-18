# PMLBmini Historical Result Audit — Dated Correction Note

- Audit date: 2026-09-17 UTC
- Checkout: `a7429e11b994d3fd9de613505ab7a5d791402057`
- Tool: `scripts/audit_pmlbmini_results.py` (read-only; never re-scores old endpoints)
- Outputs: `artifacts/egab-memory-v1/audit/{run_index.jsonl, verified_results.csv, metric_discrepancies.md, audit_summary.json}`

## What the audit verified

For every matched arm in every completed `pilot-matrix-*` campaign, the audit
cross-validated two independent sources:

- **public (inner-dev, for process curves only)**: `matched_endpoint_summary.json[].public_best_roc_auc`
  cross-checked against normalized `outcome_result.json.best_score`.
- **outer-test (final metric)**: `endpoint_results/<ARM>.json.outer_test_roc_auc`
  cross-checked against `matched_endpoint_summary.json[].outer_test_roc_auc`.

In all 732 matched arms across 14 campaigns the two sources were mutually
consistent (0 conflicts, 0 missing endpoints, 0 unavailable sources).

## Metric-substitution finding (requires a rebuild)

The compiled advantage document
`docs/experiments/pmlbmini-verified-policy-brief-advantage-results-20260913.md`
presents per-dataset mean tables in an outer-test context, **but its numbers are
the public (inner-dev) `public_best_roc_auc`, not the endpoint
`outer_test_roc_auc`.** This is the metric substitution the task book flagged.

Verified example (v10, ionosphere FREE_TEXT_BRIEF): doc = 0.9404 =
`public_best_roc_auc`; endpoint `outer_test_roc_auc` = 0.9503.

### Public- vs outer-test VER - FREE (dataset-equal means)

| version | doc (public) | endpoint (outer) | impact |
| --- | --- | --- | --- |
| v11 | +0.0030 | **-0.0005** | flagship molecule +0.0103 -> **-0.0076**; advantage not reproduced |
| v12 | +0.0012 | +0.0030 | direction preserved |
| v13 | **-0.0042** ("first negative") | **+0.0059** | **conclusion reverses** on the correct metric |
| v14 | -0.0020 | -0.0023 | similar |

**Required actions**
1. Rebuild the advantage doc tables from `endpoint_results/*.json.outer_test_roc_auc`,
   or relabel them explicitly as public/process-curve scores. They cannot be
   presented as outer-test.
2. Revise conclusion text that depended on v11's positive and v13's negative
   readings — neither survives on the correct endpoint metric.
3. No old endpoint is re-scored; the read-only audit rebuilt nothing and filled
   no missing values. Old pre-registration dates are not back-filled.

> This correction reports facts about metric provenance only. It does not assert
> that the VERIFIED_POLICY_BRIEF method is or is not effective; that judgement is
> deferred to the new `egab.pmlbmini.memory_experiment.v1` experiment (P4), whose
> final metric is the endpoint outer-test ROC-AUC.
