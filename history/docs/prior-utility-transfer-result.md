# Source utility evidence versus supported API guidance

2026-10-06. Thirty-two frozen GLM requests all deliver valid choices. On a
new composition cohort, source-validation evidence changes the selected
neighbor representation and modestly improves final MAE. API text alone does
not change the observed choices. Evidence-equipped choices exactly match a
simple source-validation minimum rule; no LLM selector advantage is shown.

## Design and information boundary

Two previously selected programs predict log10 bulk modulus. The optional
blocks are 132 Magpie composition columns in a 165-column pipeline and three
neighbor columns in a 152-column pipeline. Both include and matched-width
zero-mask alternatives are implemented by the harness. Neither choice relies
on an API exception or silently broken implementation. The agent chooses a
representation; it does not write code or run experiments.

The new 1,500/256/512 train/public/final cohort excludes all 2,023 composition
groups assigned to the preceding composition-disjoint cohort. All 2,268 source
indices also differ, and groups do not cross the new split. This remains the
same bulk-modulus dataset; prototype overlap and overlap with other historical
screens are not ruled out. The two pipelines were selected after inspecting
their earlier outcomes, before the new cohort was frozen.

Arms are N (none), R (the frozen supported API examples), E (accurate source
validation measurements), and RE (both). Four unseeded draws per block/arm
yield 32 requests. The include/omit labels A/B reverse in alternating draws,
shared across arms. All arms see the same task and available implementations.
E includes only these earlier validation MAEs, with a one-split transfer caveat:

| Block | Source include MAE | Source matched-width omit MAE |
|---|---:|---:|
| Composition | 0.097624 | 0.140353 |
| Neighbor | 0.088388 | 0.087000 |

No source final score or new-cohort quality metric enters a model payload.
Design and split precede fitting; twelve fixed RF200 predictors and all
payloads precede requests. New public/final metrics are calculated only after
all choices. Seed 42 is primary; seeds 73 and 101 are predefined sensitivity
checks. All fits preserve parameters except that seed and use training-only
median imputation. No retries, search, added fits or response repairs occurred.

## Choices and primary outcome

| Block | N include | R include | E include | RE include | Include final MAE | Omit final MAE |
|---|---:|---:|---:|---:|---:|---:|
| Composition | 4/4 | 4/4 | 4/4 | 4/4 | 0.111647 | 0.154107 |
| Neighbor | 4/4 | 4/4 | 0/4 | 0/4 | 0.099366 | 0.098406 |

For composition, every arm already chooses the useful block; added evidence
has zero observed incremental selection or quality benefit. The feature block
is useful, but this is not an agent-prior gain.

For neighbor, N and R include the block; E and RE omit it in every draw under
both label orders. E-N and RE-R final MAE differences are -0.000959 at seed
42, a 0.97% reduction relative to including the block. R-N and RE-E are zero.
The four draws reuse each selected predictor and are not four independent
prediction experiments. This is a small selected-case benefit, not a large
task-general performance effect.

## Seed sensitivity and actual realization

| Block | Seed | Include final MAE | Omit final MAE | Omit minus include |
|---|---:|---:|---:|---:|
| Composition | 42 | 0.111647 | 0.154107 | +0.042460 |
| Composition | 73 | 0.110605 | 0.155077 | +0.044471 |
| Composition | 101 | 0.112052 | 0.155289 | +0.043236 |
| Neighbor | 42 | 0.099366 | 0.098406 | -0.000959 |
| Neighbor | 73 | 0.100475 | 0.099419 | -0.001056 |
| Neighbor | 101 | 0.098710 | 0.097985 | -0.000725 |

The ordering transfers on all three predefined forest seeds: include the
composition block and omit the neighbor block. For neighbor the MAE reductions
are 0.97%, 1.05% and 0.73%. The primary record-level comparison has 262/512
omit wins and 250 losses, so this is not a broad per-record dominance. Seeds
share the same task, split and feature matrices and cannot establish population
replication. MAE is the registered objective; other metrics need not agree.

The complete neighbor helper was traced on every new structure: zero caught
exceptions on 2,268 inputs, with its three values exactly matching the saved
matrix. Composition extraction also records zero ElementProperty errors.
Masks alter only the named blocks and preserve width and all other columns;
forest feature-subsampling interactions remain possible. These checks separate
valid implementation from downstream utility without attributing the effect
to an individual descriptor or a chemical mechanism.

## Simple-rule comparison and implication

All sixteen E/RE decisions equal the deterministic rule that chooses the
smaller source-validation MAE. That rule achieves exactly the same target
predictions without a model call. The post-hoc current-public rule also picks
the same options for all seeds, but it has target feedback absent from every
agent arm and is a separate comparator.

The supported local conclusion is that empirical utility evidence can change
a decision that API-validity text leaves unchanged, and that this selected
ordering transfers to new compositions in one dataset. Here evidence helps
by avoiding an unnecessary method, not by explaining another implementation.
This suggests testing EGAB briefs that record comparative results, their
context and limitations alongside API instructions. It does not establish
general evidence-transfer reliability, LLM selection value, usefulness on
unseen tasks, or whether the agent would conduct the right comparison itself.

## Artifacts

Protocol: `docs/prior-utility-transfer-protocol.md`.
Runner: `paper/analysis/run_prior_utility_transfer.py`.
Records: `paper/analysis/results/prior_utility_transfer_raw/`, including
`design.json`, frozen source indices/groups, `fits.jsonl`, `manifest.json`,
`started.jsonl`, `runs.jsonl`, matrices, twelve predictions, `analysis.json`,
`completion_audit.json` and `selection_and_transfer_audit.json`.

The independent audit makes zero model calls and zero fits, verifies shared
contexts/exact materials, label mapping, source/payload/prediction hashes,
split separation, full-helper realization and paired record errors. Usage is
14,472 prompt and 229 completion tokens, with zero reported reasoning tokens.
Summed request duration is 19.469 seconds, not parallel wall time.
