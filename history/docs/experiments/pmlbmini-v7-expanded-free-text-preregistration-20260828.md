# PMLBmini v7 Expanded FREE_TEXT Ablation Preregistration

- Freeze date: 2026-08-28 UTC
- Status: frozen before any v7 endpoint result was generated
- Base condition: PMLBmini v3 belief-loop-v11
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v7-v3-expanded-paper-metadata-9block/`
- Arm source: `docs/experiments/pmlbmini-v7-expanded-free-text-arm-artifacts/`

## Question

Does expanding the v3 `FREE_TEXT_BRIEF` with the source paper's title, authors, arXiv v1
submission time, and abstract content change matched PMLBmini endpoint behavior relative to
`NO_BRIEF` and the unchanged v3 `VERIFIED_POLICY_BRIEF`?

This is a small engineering ablation. It is not powered for a confirmatory treatment-effect
claim.

## Frozen Arms

- `NO_BRIEF`: no EGAB artifact.
- `FREE_TEXT_BRIEF`: the exact v3 free-text evidence plus paper title, authors, source/version,
  submission time, and a faithful paraphrase of the arXiv v1 abstract. A structured
  `evidence_provenance.json` repeats those fields for audit.
- `VERIFIED_POLICY_BRIEF`: exact byte copies of the v3 `agent_brief.md` and `policy_ir.json`.

The added publication metadata is route-context and provenance evidence only. It is not an
endpoint score or proof that a route is optimal.

## Frozen Matrix

The 27-block design is reduced to nine blocks by retaining all three selected datasets and all
three outer folds while fixing the agent seed before execution:

- datasets: `parity5`, `clean1`, `analcatdata_lawsuit`
- outer folds: `0`, `1`, `2`
- agent seed: `230824`
- total: `3 datasets x 3 folds x 1 seed = 9 blocks`

Using one seed preserves dataset and split coverage. The seed is the first seed in the existing
v3 preregistered seed list and was selected before viewing v7 results.

## Runtime Contract

- DeepScientist model: `gpt-5.6-luna`
- reasoning effort: `low`
- skill: `optimize`, matching v3
- per-arm budget: exactly one frozen baseline plus two atomic candidate evaluations
- maximum evaluator records: `3`
- metric: public inner-dev ROC-AUC for search; sealed outer-test ROC-AUC for endpoint comparison
- block concurrency: at most two blocks
- arm concurrency: disabled; each block follows its frozen hashed arm order
- source dataset commit: `7350c02b7cddc5fdba1e211d3b3aa2804916d4e0`

## Frozen Artifact Hashes

| Artifact | SHA-256 |
| --- | --- |
| `FREE_TEXT_BRIEF/free_text_brief.md` | `e60b8ed54be8e65c15c4a5fc4720330444a22f0c005c482a2ef8bd52a2ddefe0` |
| `FREE_TEXT_BRIEF/evidence_provenance.json` | `2dec59a28db2450d519281443494aa5938348fa6ebbc332359699dc9df0ca6da` |
| `VERIFIED_POLICY_BRIEF/agent_brief.md` | `215cfac2727979e5df35f40bbf8f3379ed88813946be1cfeb56fbd56ccf0373d` |
| `VERIFIED_POLICY_BRIEF/policy_ir.json` | `9bf25d6e135c9b93a9bf6627b6aa7e35fa73997420df035cab6826610af75619` |

The two VERIFIED hashes are identical to all 27 v3 copies.

## Reporting

Report all nine matched blocks, arm macro means, `VERIFIED - NO`, `VERIFIED - FREE`, and
`FREE - NO`. Also report win/tie/loss counts and provenance/audit completeness. No block may be
discarded based on direction. A failed arm may only be retried under the existing archive and
finite-history recovery contract; scores must never be synthesized.

## Results (Appended After Matrix Completion)

The frozen matrix completed with `planned_blocks=9`, `completed_blocks=9`, and
`failed_blocks=0`. The machine-readable result record is
`docs/experiments/pmlbmini-v7-expanded-free-text-results-20260828.json`; the full narrative and
v3 comparison are in section 19 of
`docs/experiments/deepscientist-egab-ablation-progress-20260823.md`.

All 27 arms have a valid normalized outcome, exactly three evaluator records, an `ok` post-run
audit, an `ok` model audit, and an `ok` immutable-file audit. All nine expanded FREE_TEXT arms
reported both `free_text_brief.md` and `evidence_provenance.json`, including title, authors,
version, timestamp, and abstract summary. One VERIFIED arm was conservatively collected from its
three finite real records after the control process remained alive; no score was synthesized.

Across the nine blocks, mean outer-test ROC-AUC was `0.725573` for NO_BRIEF, `0.734203` for the
expanded FREE_TEXT, and `0.731244` for VERIFIED. Expanded FREE_TEXT minus NO_BRIEF was
`+0.008630`; expanded FREE_TEXT minus VERIFIED was `+0.002959`. The corresponding win/tie/loss
counts were `4/4/1` against NO_BRIEF and `2/4/3` against VERIFIED. These are descriptive results
from one agent seed, not a confirmatory treatment-effect estimate.
