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

## Results (2026-08-30 UTC)

The selected matrix completed all `27/27` blocks and `81/81` arms. Every selected arm has a valid
normalized outcome, exactly three evaluator records, an `ok` post-run/budget/model/immutable-file
audit, an explicit `experiment` skill launch, and a sealed endpoint result. All 27 selected
expanded FREE_TEXT traces name both mounted artifacts and include the title, authors, arXiv
version, timestamp, and abstract summary. No score was synthesized.

| dataset | fold | seed | NO | expanded FREE | VERIFIED | V - NO | V - FREE | FREE - NO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| analcatdata_lawsuit | 0 | 230824 | 0.995935 | 0.975610 | 0.997967 | +0.002033 | +0.022358 | -0.020325 |
| analcatdata_lawsuit | 0 | 230825 | 0.996951 | 0.997967 | 0.996951 | +0.000000 | -0.001016 | +0.001016 |
| analcatdata_lawsuit | 0 | 230826 | 0.995935 | 0.997967 | 0.995935 | +0.000000 | -0.002033 | +0.002033 |
| analcatdata_lawsuit | 1 | 230824 | 0.971545 | 0.993902 | 0.991870 | +0.020325 | -0.002033 | +0.022358 |
| analcatdata_lawsuit | 1 | 230825 | 0.971545 | 0.993902 | 0.993902 | +0.022358 | +0.000000 | +0.022358 |
| analcatdata_lawsuit | 1 | 230826 | 0.987805 | 0.997967 | 0.993902 | +0.006098 | -0.004065 | +0.010163 |
| analcatdata_lawsuit | 2 | 230824 | 0.970018 | 0.989418 | 0.970018 | +0.000000 | -0.019400 | +0.019400 |
| analcatdata_lawsuit | 2 | 230825 | 0.971781 | 0.987654 | 0.987654 | +0.015873 | +0.000000 | +0.015873 |
| analcatdata_lawsuit | 2 | 230826 | 0.978836 | 0.987654 | 0.987654 | +0.008818 | +0.000000 | +0.008818 |
| clean1 | 0 | 230824 | 0.995330 | 1.000000 | 0.999517 | +0.004187 | -0.000483 | +0.004670 |
| clean1 | 0 | 230825 | 0.996618 | 1.000000 | 1.000000 | +0.003382 | +0.000000 | +0.003382 |
| clean1 | 0 | 230826 | 0.999517 | 0.999517 | 0.999517 | +0.000000 | +0.000000 | +0.000000 |
| clean1 | 1 | 230824 | 0.999517 | 0.999517 | 0.991787 | -0.007729 | -0.007729 | +0.000000 |
| clean1 | 1 | 230825 | 0.991787 | 1.000000 | 1.000000 | +0.008213 | +0.000000 | +0.008213 |
| clean1 | 1 | 230826 | 0.998873 | 0.999517 | 0.998873 | +0.000000 | -0.000644 | +0.000644 |
| clean1 | 2 | 230824 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 | +0.000000 |
| clean1 | 2 | 230825 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 | +0.000000 |
| clean1 | 2 | 230826 | 1.000000 | 1.000000 | 1.000000 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 0 | 230824 | 0.066667 | 0.066667 | 0.066667 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 0 | 230825 | 0.066667 | 0.066667 | 0.066667 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 0 | 230826 | 0.066667 | 0.066667 | 0.066667 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 1 | 230824 | 0.166667 | 0.166667 | 0.166667 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 1 | 230825 | 0.166667 | 0.166667 | 0.166667 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 1 | 230826 | 0.166667 | 0.166667 | 0.166667 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 2 | 230824 | 0.400000 | 0.360000 | 0.400000 | +0.000000 | +0.040000 | -0.040000 |
| parity5 | 2 | 230825 | 0.360000 | 0.360000 | 0.360000 | +0.000000 | +0.000000 | +0.000000 |
| parity5 | 2 | 230826 | 0.400000 | 0.400000 | 0.360000 | -0.040000 | -0.040000 | +0.000000 |

| dataset | mean NO | mean expanded FREE | mean VERIFIED | mean V - NO | mean V - FREE | mean FREE - NO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| analcatdata_lawsuit | 0.982261 | 0.991338 | 0.990651 | +0.008389 | -0.000688 | +0.009077 |
| clean1 | 0.997960 | 0.999839 | 0.998855 | +0.000895 | -0.000984 | +0.001879 |
| parity5 | 0.206667 | 0.202222 | 0.202222 | -0.004444 | +0.000000 | -0.004444 |
| all 27 blocks | 0.728963 | 0.731133 | 0.730576 | +0.001613 | -0.000557 | +0.002170 |

Strict win/tie/loss counts are `12/13/2` for expanded FREE_TEXT versus NO, `9/16/2` for expanded
FREE_TEXT versus VERIFIED, `9/16/2` for VERIFIED versus NO, and `2/16/9` for VERIFIED versus
expanded FREE_TEXT. Expanded FREE_TEXT therefore has the highest v8 macro mean, driven mainly by
`analcatdata_lawsuit`; it is worse on `parity5/fold2/seed230824` and tied on most parity blocks.

On the same 27 v6 blocks, the NO/FREE/VERIFIED macro means were `0.726071`, `0.731168`, and
`0.730289`. The corresponding v8-minus-v6 changes are `+0.002892`, `-0.000035`, and `+0.000287`.
Thus the expanded FREE_TEXT mean is essentially unchanged from v6, while unchanged control arms
also moved. Cross-run differences remain a mixture of treatment and stochastic agent routing and
are not a causal estimate of the added abstract.

NFS exhausted both bytes and inodes during execution. Nineteen selected blocks remain in the
primary output root and eight selected blocks are in `/tmp/egabnew-v8-staging-recovery` under the
distinct `v8-v6-expanded-free-text-experiment-staging-recovery` namespace. Six incomplete attempts
were archived by the retry protocol and one incomplete NFS lawsuit workspace was superseded by a
complete staging block. A valid original `clean1/fold1/seed230826` block was also preserved but
excluded after its FREE_TEXT trace omitted detailed source fields; a full audit-driven block retry
produced the selected trace-complete replacement. Redundant generated caches and duplicate Git
objects were pruned after audits, while normalized records, histories, logs, retry manifests, and
endpoints were preserved.

The machine-readable record is
`docs/experiments/pmlbmini-v8-v6-expanded-free-text-results-20260830.json`. It includes every block,
the same-block v6 scores and deltas, 81 per-arm SHA-256 record entries, audit counts, namespaces,
and recovery provenance.
