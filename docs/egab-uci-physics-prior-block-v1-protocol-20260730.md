# UCI Physical Prior Block V1 Protocol

## Status

Frozen before any task-agent or treatment call. This is a new benchmark family;
none of Yacht Hydrodynamics, Concrete Strength, or Energy Efficiency has an EGAB
treatment outcome in the current workspace.

## Fixed Task Set

| Task | UCI DOI | Rows | Owner target | Independent group |
|---|---|---:|---|---|
| Yacht Hydrodynamics | `10.24432/C5XG7R` | 308 | Residuary resistance | Hull geometry |
| Concrete Compressive Strength | `10.24432/C5PK67` | 1,030 | Strength in MPa | Exact mixture and age |
| Energy Efficiency | `10.24432/C51307` | 768 | Heating load | Base building geometry |

The complete three-task set is fixed. A failed task is not replaced. Data are
split deterministically by independent group into train, public, screening, and
confirmatory-hidden partitions. Public and screening labels are owner-only;
confirmatory-hidden metrics are not computed during selection or public gating.

## Source Lock

All material was downloaded before agent execution to
`D:/My work/egab_runs/uci_physics_prior_block_source_20260730`.

| Artifact | SHA-256 |
|---|---|
| `yacht_hydrodynamics.zip` | `aa52b68f88c4bb552187a53ef4c5753fa178f6a36035a3771c5bc04e078487ac` |
| `concrete_compressive_strength.zip` | `dad85d14de8aee4e07479daa774e6b569a313715b71a3b92c95a07cf91c2c9a7` |
| `energy_efficiency.zip` | `499441eee27929a4b00417f58fd8c63c9cc14b8a71520cd0dd27fcb626738351` |
| `uci_yacht_metadata.json` | `8209630ee450dc5dedd8912476b7f79d9a1edaf4554067f046940883fb0b440b` |
| `uci_concrete_metadata.json` | `e6bf60c33164024edd612f205e429b48cf66a08b639184567e24536c5e3f8e03` |
| `uci_energy_metadata.json` | `10268f9959180335fa69976427c3d101f33067b13ed3459cc727b5358fd20176` |

The Concrete and Energy source papers are closed access according to OpenAlex,
so no PDF is claimed. Their DOI metadata and the official UCI records are kept;
the prior compiler may not invent unseen paper content.

## Treatment-Blind Headroom Gate

Each task receives one `NATIVE` AutoResearch round through local Codex with no
evidence, prior, task identity, feature semantics, or endpoint history mounted.
A task is admitted only when all conditions hold:

1. Public and independent screening submissions are valid.
2. Public normalized RMSE improves by at least `0.03` over the frozen starter.
3. Screening normalized RMSE improves by at least `0.03`.
4. Screening normalized RMSE remains above `0.10`, avoiding immediate saturation.
5. There is no retry, owner leakage, network use, or evaluator drift.

If the frozen starter screening NRMSE is already at or below `0.10`, the task is
deterministically rejected without an agent call: no improving candidate can
both reduce NRMSE by `0.03` and finish above the same saturation threshold.

At least two of the three fixed tasks must pass. Otherwise this block closes
without generating treatment arms.

## Frozen Build

- Root: `D:/My work/egab_runs/uci_physics_prior_block_v1_20260730`.
- Block manifest SHA-256: `1e4566db47b076c1df7695b7153a5031e6d191d3a3f216bf3e75a29b5143c7dd`.
- Build status: no agent calls, no treatment outcomes, and no hidden metrics.
- Yacht starter screening NRMSE: `0.056738`; it is rejected by the unchanged
  saturation gate without spending a model call.
- Concrete starter screening NRMSE: `0.288146`.
- Energy starter screening NRMSE: `0.222833`.

Because the task set cannot be replaced, both Concrete and Energy must pass the
Native headroom gate for treatment generation to be allowed.

## Prior Mechanism

For admitted tasks, the local source store may compile probabilities only over
algorithm-independent physical properties: dimensionless velocity/geometry
interaction, nonlinear mixture-age dependence, and geometry/glazing interaction.
Factor text may identify feature semantics, but may not name a model, feature
formula, candidate list, or expected endpoint score.

`LITERATURE_PRIOR` and `UNIFORM_PRIOR` use identical factors and open Python
proposal space. They differ only in the frozen task-start probabilities and the
resulting single startup draw. Prior context is available in round 1 only. There
is no reranking, utility bridge, candidate set, or online prior update.

## Next Freeze

Only after the headroom decision is durable may a separate public treatment
protocol freeze arm count, startup draws, execution order, and continuation
gate. Confirmatory-hidden evaluation remains forbidden until that public gate
passes.
