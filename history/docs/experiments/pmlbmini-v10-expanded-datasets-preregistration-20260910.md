# PMLBmini v10 Expanded-Datasets Preregistration

- Freeze date: 2026-09-10 UTC
- Status: frozen before any v10 endpoint result is generated
- Base condition: PMLBmini v6/v9 belief-loop-v11 with the DeepScientist `optimize` skill (matching v9)
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v10-expanded-datasets/`
- Arm source: `artifacts/five-paper-reuse/pmlbmini/arm_artifacts/paper-source-date-v1/`

## Question

Does the EGAB `VERIFIED_POLICY_BRIEF` route prior change matched PMLBmini endpoint behavior
relative to `NO_BRIEF` and `FREE_TEXT_BRIEF` on a new, larger set of real tabular datasets?
This extends the v3/v6 original datasets (`parity5`, `clean1`, `analcatdata_lawsuit`) and the v9
extension (`sonar`, `backache`, `spect`) to test whether the conservative linear-first route's
"anti-overfitting" benefit generalizes.

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: the standard v6-lineage free-text evidence prose (E_PMLB_GENERAL_1/2),
  paper source date included.
- `VERIFIED_POLICY_BRIEF`: byte-identical v6 `agent_brief.md` and `policy_ir.json`.

Frozen artifact hashes (source `paper-source-date-v1`):
| Artifact | SHA-256 |
| --- | --- |
| `VERIFIED_POLICY_BRIEF/agent_brief.md` | `215cfac2727979e5df35f40bbf8f3379ed88813946be1cfeb56fbd56ccf0373d` |
| `VERIFIED_POLICY_BRIEF/policy_ir.json` | `9bf25d6e135c9b93a9bf6627b6aa7e35fa73997420df035cab6826610af75619` |
| `FREE_TEXT_BRIEF/free_text_brief.md` | `f3d3f939abf2c374e93ec29bb4ed707a8c7cb98fd147d62e81072ef5ffa75303` |
| `FREE_TEXT_BRIEF/evidence_provenance.json` | provenance file repeats source date for audit |

## Frozen Matrix

- datasets: `ionosphere`, `heart_statlog`, `saheart`
- outer folds: `0`, `1`, `2`
- agent seeds: `230824`, `230825`, `230826`
- total: `3 datasets x 3 folds x 3 seeds = 27 blocks`
- arms per block: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`
- total DeepScientist arms: `81`

All blocks must be reported. No block may be removed or rerun based on score direction.

## Runtime Contract

- DeepScientist model: `gpt-5.6-luna`
- reasoning effort: `low`
- skill: `optimize`, matching v9
- runner: `codex`
- device: `cpu`
- per-arm budget: exactly one frozen baseline plus two atomic candidate evaluations
- maximum evaluator records: `3`
- metric: public inner-dev ROC-AUC for search; sealed outer-test ROC-AUC for endpoint comparison
- source dataset commit: `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`

## Audit And Recovery Contract

Every arm must have a valid normalized outcome, exactly three evaluator records, an `ok` budget
audit, the declared model, and an `ok` immutable-file audit. No score may be synthesized. An
incomplete or invalid arm remains failed unless retried under the existing `--retry-failed`
archive contract. Endpoints stay sealed until a block's three matched arms complete and pass audit.

## Reporting

Report all 27 matched rows, dataset and overall macro means, `VERIFIED - NO`, `VERIFIED - FREE`,
and `FREE - NO`, with win/tie/loss counts. Compare with the same v9 blocks for each arm without
treating cross-run changes as a causal estimate. This is an engineering ablation, not a
confirmatory treatment-effect study.
