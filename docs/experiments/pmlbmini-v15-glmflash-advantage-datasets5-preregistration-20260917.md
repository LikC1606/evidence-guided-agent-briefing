# PMLBmini v15-GLMFlash Advantage-Datasets-5 Preregistration

- Freeze date: 2026-09-17 UTC
- Status: frozen before any v15 endpoint result is generated
- Base condition: PMLBmini v10/v11/v12/v13/v14-lineage DeepScientist `optimize` skill, glm-flash
- Model: `glm-flash`, reasoning effort `low`, runner `codex`, device `cpu`
- Purpose: extend the VERIFIED_POLICY_BRIEF advantage probe to the next unused mid-dimensional
  datasets (9–13 feature spread). These are the highest-feature datasets still unrun after
  v10–v14. v13 showed the reproducible VER >= FREE signal does not replicate on its low-dim
  sets; v14 (in progress) covers the higher-feature sets. v15 provides the next-mid-dim data
  points (glass2 9f, heart_c 13f, hungarian 13f) to test where the advantage holds.
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v15-glmflash-advantage-datasets5/`
- Arm source: `artifacts/five-paper-reuse/pmlbmini/arm_artifacts/paper-source-date-v1/` (byte-identical to v10/v11/v12/v13/v14)

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: standard v6-lineage free-text evidence prose (E_PMLB_GENERAL_1/2).
- `VERIFIED_POLICY_BRIEF`: byte-identical v6 `agent_brief.md` and `policy_ir.json`.

## Frozen Matrix

- datasets: `heart_c` (303x13, ratio 0.836), `hungarian` (294x13, ratio 0.564), `glass2` (163x9, ratio 0.874)
- outer folds: `0`, `1`, `2`
- agent seeds: `230824`, `230825`  (reduced two-seed probe, matching v11/v12/v13/v14)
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
treat cross-run comparisons as descriptive. Combined with v2/v6/v9/v10/v11/v12/v13/v14
evidence in the compiled advantage document.
