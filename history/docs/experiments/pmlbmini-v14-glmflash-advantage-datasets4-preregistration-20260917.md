# PMLBmini v14-GLMFlash Advantage-Datasets-4 Preregistration

- Freeze date: 2026-09-17 UTC
- Status: frozen before any v14 endpoint result is generated
- Base condition: PMLBmini v10/v11/v12/v13-lineage DeepScientist `optimize` skill, glm-flash
- Model: `glm-flash`, reasoning effort `low`, runner `codex`, device `cpu`
- Purpose: extend the VERIFIED_POLICY_BRIEF advantage probe to new unused mid/high-dimension
  datasets (13–22 feature spread) to test whether the reproducible VER >= FREE signal,
  which failed to replicate on v13's low-dimension sets, returns on mid/high-dimension data.
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v14-glmflash-advantage-datasets4/`
- Arm source: `artifacts/five-paper-reuse/pmlbmini/arm_artifacts/paper-source-date-v1/` (byte-identical to v10/v11/v12/v13)

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: standard v6-lineage free-text evidence prose (E_PMLB_GENERAL_1/2).
- `VERIFIED_POLICY_BRIEF`: byte-identical v6 `agent_brief.md` and `policy_ir.json`.

## Frozen Matrix

- datasets: `horse_colic` (368x22, ratio 0.586), `vote` (435x16, ratio 0.629), `heart_h` (294x13, ratio 0.564)
- outer folds: `0`, `1`, `2`
- agent seeds: `230824`, `230825`  (reduced two-seed probe, matching v11/v12/v13)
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
treat cross-run comparisons as descriptive. Combined with v2/v6/v9/v10/v11/v12/v13 evidence in
the compiled advantage document.
