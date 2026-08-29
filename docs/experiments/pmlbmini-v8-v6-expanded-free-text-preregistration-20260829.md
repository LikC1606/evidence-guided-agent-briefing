# PMLBmini v8 v6-Derived Expanded FREE_TEXT Preregistration

- Freeze date: 2026-08-29 UTC
- Status: frozen before any v8 endpoint result is generated
- Base condition: PMLBmini v6 belief-loop-v11 with the DeepScientist `experiment` skill
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v8-v6-expanded-free-text-experiment-skill/`
- Arm source: `docs/experiments/pmlbmini-v8-v6-expanded-free-text-arm-artifacts/`

## Question

Under the complete v6 runtime and matrix contract, does adding the source paper's abstract to the
v6 FREE_TEXT evidence change matched PMLBmini endpoint behavior relative to `NO_BRIEF`, the
unchanged v6 `VERIFIED_POLICY_BRIEF`, and the historical v6 results?

The v6 prose already contains the paper title, authors, arXiv v1 version, and submission time.
This treatment preserves that prose and adds a faithful abstract paraphrase plus explicit
machine-auditable title, version, timestamp, and abstract fields. Paper metadata remains route
context and provenance evidence only; it is not endpoint evidence or proof of route optimality.

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: exact v6 FREE_TEXT content plus the paper abstract summary and its claim
  boundary. The structured provenance file preserves every v6 field and adds canonical title,
  version, timestamp, and abstract-summary fields.
- `VERIFIED_POLICY_BRIEF`: byte-identical copies of the v6 `agent_brief.md` and `policy_ir.json`.

No v6 score, endpoint prediction, candidate, or run history is mounted into a v8 arm.

## Frozen Matrix

- datasets: `parity5`, `clean1`, `analcatdata_lawsuit`
- outer folds: `0`, `1`, `2`
- agent seeds: `230824`, `230825`, `230826`
- total: `3 datasets x 3 folds x 3 seeds = 27 blocks`
- arms per block: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`
- total DeepScientist arms: `81`

All blocks must be reported. No block may be removed or rerun based on score direction.

## Runtime Contract

- DeepScientist model: `gpt-5.6-luna`
- reasoning effort: `low`
- skill: `experiment`, matching v6
- per-arm budget: exactly one frozen baseline plus two atomic candidate evaluations
- maximum evaluator records: `3`
- metric: public inner-dev ROC-AUC for search; sealed outer-test ROC-AUC for endpoint comparison
- block concurrency: at most two blocks
- arm concurrency: disabled; each block follows its frozen hashed arm order
- source dataset commit: `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`
- arm timeout: `1800` seconds

## Frozen Artifact Hashes

| Artifact | SHA-256 |
| --- | --- |
| `FREE_TEXT_BRIEF/free_text_brief.md` | `3a921482b4fbef97f7d6c0c14f7c120572ca3efea228b4b8d4079c01b0d8908d` |
| `FREE_TEXT_BRIEF/evidence_provenance.json` | `dd3b42efd85afcfb34b00d8e97f3ba7c401997f0efc06f2257e8e1cec5ffef71` |
| `VERIFIED_POLICY_BRIEF/agent_brief.md` | `215cfac2727979e5df35f40bbf8f3379ed88813946be1cfeb56fbd56ccf0373d` |
| `VERIFIED_POLICY_BRIEF/policy_ir.json` | `9bf25d6e135c9b93a9bf6627b6aa7e35fa73997420df035cab6826610af75619` |

The two VERIFIED hashes equal all 27 v6 copies. The v6 FREE_TEXT and provenance source hashes are
`f3d3f939abf2c374e93ec29bb4ed707a8c7cb98fd147d62e81072ef5ffa75303` and
`6a018e898dcf91387dfbf42bb63e4e25008de79733904bbbbdaf99646c07ad91` respectively.

## Audit And Recovery Contract

Every arm must have a valid normalized outcome, exactly three evaluator records, an `ok` budget
audit, the declared model, and an `ok` immutable-file audit. Every expanded FREE_TEXT trace must
name both mounted artifacts and include title, authors, version, timestamp, and abstract summary.

If the DeepScientist control process remains alive after a valid outcome and exactly three finite
evaluator records exist, the existing conservative collector may close the arm from those real
records. No score may be synthesized. An incomplete or invalid arm remains failed unless retried
under the existing `--retry-failed` archive contract.

## Reporting

Report all 27 matched rows, dataset and overall macro means, `VERIFIED - NO`,
`VERIFIED - FREE`, and `FREE - NO`, with win/tie/loss counts. Compare v8 with the same 27 v6
blocks for each arm, while treating cross-run changes as a mixture of treatment and stochastic
agent route selection rather than a causal estimate. This is an engineering ablation, not a
confirmatory treatment-effect study.
