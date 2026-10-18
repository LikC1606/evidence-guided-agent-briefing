# PMLBmini v11-GLMFlash Advantage-Datasets Preregistration

- Freeze date: 2026-09-13 UTC
- Status: frozen before any v11 endpoint result is generated
- Base condition: PMLBmini v10-lineage DeepScientist `optimize` skill, glm-flash
- Model: `glm-flash`, reasoning effort `low`, runner `codex`, device `cpu`
- Purpose: extend VERIFIED_POLICY_BRIEF advantage probing to three NEW high-dimensional
  datasets (not previously run), where structured/verified-policy evidence is expected to
  affect route choice most (consistent with the reproducible VERIFIED edge on `clean1`
  (168 features) and `sonar` (60 features) in v2/v6/v9).
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v11-glmflash-advantage-datasets/`
- Arm source: `artifacts/five-paper-reuse/pmlbmini/arm_artifacts/paper-source-date-v1/` (byte-identical to v10)

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: standard v6-lineage free-text evidence prose (E_PMLB_GENERAL_1/2).
- `VERIFIED_POLICY_BRIEF`: byte-identical v6 `agent_brief.md` and `policy_ir.json`.

Note: v11 is a reduced-seed probe to bound cost while keeping the paired three-arm comparison.
It is a follow-up sensitivity probe, not a confirmatory estimate on its own; conclusions are
drawn jointly with v2/v6/v9/v10 evidence in the compiled advantage document.

## Frozen Matrix

- datasets: `molecular_biology_promoters`, `spectf`, `colic`
- outer folds: `0`, `1`, `2`
- agent seeds: `230824`, `230825`  (reduced two-seed probe)
- total: `3 datasets x 3 folds x 2 seeds = 18 blocks`, 54 arms
- arms per block: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`

## Runtime Contract

- per-arm budget: one frozen baseline plus two atomic candidate evaluations
- maximum evaluator records: `3`
- metric: public inner-dev ROC-AUC for search; sealed outer-test ROC-AUC for endpoint
- source dataset commit: `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`

## Audit And Recovery Contract

Every arm must have a valid normalized outcome, exactly three evaluator records, an `ok`
budget audit, the declared model, and an `ok` immutable-file audit. No score may be
synthesized. Invalid/incomplete arms are retried under the existing `--retry-failed`
contract. Endpoints stay sealed until a block's three matched arms complete and pass audit.

## Reporting

Report all matched rows, per-dataset and overall macro means, `VERIFIED - NO`,
`VERIFIED - FREE`, and `FREE - NO` with win/tie/loss counts. Flag which datasets show a
`VERIFIED_POLICY_BRIEF` advantage. Because the model and seed set differ from earlier runs,
treat cross-run comparisons as descriptive.
