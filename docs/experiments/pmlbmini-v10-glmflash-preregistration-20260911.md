# PMLBmini v10-GLMFlash Expanded-Datasets Preregistration

- Freeze date: 2026-09-11 UTC
- Status: frozen before any v10-glmflash endpoint result is generated
- Base condition: PMLBmini v6/v9 belief-loop-v11 with the DeepScientist `optimize` skill
- Model: `glm-flash` (substituted for the v9 `gpt-5.6-luna`; the local gateway does not serve
  `gpt-5.6-luna` and offers `Qwen/Qwen_claude/deepseek/deepseek_pro/glm-flash`). This breaks
  strict model comparability with v9; results are an engineering/exploratory probe, not a
  v9-delta confirmatory estimate.
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v10-glmflash-expanded-datasets/`
- Arm source: `artifacts/five-paper-reuse/pmlbmini/arm_artifacts/paper-source-date-v1/`

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: standard v6-lineage free-text evidence prose (E_PMLB_GENERAL_1/2).
- `VERIFIED_POLICY_BRIEF`: byte-identical v6 `agent_brief.md` and `policy_ir.json`.

Frozen artifact hashes (source `paper-source-date-v1`):
| Artifact | SHA-256 |
| --- | --- |
| `VERIFIED_POLICY_BRIEF/agent_brief.md` | `215cfac2727979e5df35f40bbf8f3379ed88813946be1cfeb56fbd56ccf0373d` |
| `VERIFIED_POLICY_BRIEF/policy_ir.json` | `9bf25d6e135c9b93a9bf6627b6aa7e35fa73997420df035cab6826610af75619` |
| `FREE_TEXT_BRIEF/free_text_brief.md` | `f3d3f939abf2c374e93ec29bb4ed707a8c7cb98fd147d62e81072ef5ffa75303` |

## Frozen Matrix

- datasets: `ionosphere`, `heart_statlog`, `saheart`
- outer folds: `0`, `1`, `2`
- agent seeds: `230824`, `230825`, `230826`
- total: `3 datasets x 3 folds x 3 seeds = 27 blocks`, 81 arms
- arms per block: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`

## Runtime Contract

- DeepScientist model: `glm-flash`
- reasoning effort: `low`
- skill: `optimize`
- runner: `codex`
- device: `cpu`
- per-arm budget: one frozen baseline plus two atomic candidate evaluations
- maximum evaluator records: `3`
- metric: public inner-dev ROC-AUC for search; sealed outer-test ROC-AUC for endpoint
- source dataset commit: `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`

## Audit And Recovery Contract

Every arm must have a valid normalized outcome, exactly three evaluator records, an `ok` budget
audit, the declared model, and an `ok` immutable-file audit. No score may be synthesized. An
incomplete or invalid arm remains failed unless retried under the existing `--retry-failed`
contract. Endpoints stay sealed until a block's three matched arms complete and pass audit.

## Reporting

Report all 27 matched rows, dataset and overall macro means, `VERIFIED - NO`, `VERIFIED - FREE`,
and `FREE - NO`, with win/tie/loss counts. Because the model differs from v9, treat any comparison
with v9 as descriptive and non-causal.
