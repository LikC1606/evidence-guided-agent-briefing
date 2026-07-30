# Glider Dynamics Hidden Confirmatory Result V1

The preregistered hidden gate passed. Literature-prior task-start sampling
improved natural-stratum-weighted hidden NMSE in both agent frameworks.

| Framework | Public effect | Hidden effect | Shared true | Literature-only true | Shared false | Pair signs (+/0/-) |
|---|---:|---:|---:|---:|---:|---:|
| DeepScientist | +0.111868 | +0.187788 | -0.055330 | +0.861810 | +0.000000 | 1/3/2 |
| AutoResearch | +0.144112 | +0.202875 | -0.918495 | +0.861810 | +1.786679 | 2/2/2 |

Positive values mean that Literature achieved lower NMSE than Uniform. The
equal-framework hidden effect is `+0.195331`.

## Frozen Gate

- [x] DeepScientist hidden effect is strictly positive.
- [x] AutoResearch hidden effect is strictly positive.
- [x] All 24 frozen public-selected methods are valid.
- [x] Every method was evaluated exactly once.
- [x] Hidden evaluation made zero model calls.
- [x] There was no retry or selective rerun.

## Interpretation

This supports the intended prior-distribution mechanism on a second benchmark
family: a literature-derived task-start belief changes the probability of
starting from a useful structural state, and the resulting expected hidden
utility is positive in both DeepScientist and AutoResearch. It does not show
that the prior helps every run. The shared-true effects are negative, while the
benefit is concentrated in strata where the sampled prior states differ.

The paired sign tests are descriptive and not significant (`p=1.0` two-sided
in both frameworks). There is one 80-row hidden split and only six pairs per
framework, including singleton natural strata. The result therefore supports a
bounded task-level and cross-framework replication claim, not a broad
population or formal significance claim.

The DeepScientist source run retains its documented public-label isolation
limitation: a frozen command audit found no access, but the labels were
physically present in the old development workspaces. The independent
AutoResearch replication physically excluded them from all 12 workspaces.

## Provenance

- Frozen code commit: `3553378`.
- Protocol SHA-256: `0b03866717607a7ca10086e9e967cd95f1f3480db42e98cc7c158adce66601c7`.
- Plan SHA-256: `7156bcb33dda3a691af2a046de717ba9740bdadf70d4e46f46e710b30f4617d6`.
- Owner evaluator SHA-256: `c5b3e977d28fb42ca91d4571809cf194abc440464ca35678b5185356bd4da200`.
- Result root: `D:/My work/egab_runs/glider_dynamics_hidden_confirmatory_v1_20260730`.
