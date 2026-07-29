# EGAB Ising Z2 Development Screen

Date: 2026-07-29

## Decision

Keep this experiment as a development-only mechanism result. Do not use it as
evidence that EGAB outperforms a Native research agent, and do not run the
hidden endpoint.

## Result

The frozen literature sources produced `Beta(6, 1)`, or
`P(Z2 label invariance)=0.857143`. The matched Uniform arm used the same
property statement with probability `0.5`; neither arm received a model,
algorithm, augmentation, or complete solution route.

| Arm | Public ROC-AUC |
|---|---:|
| Uniform Prior | `0.906106` |
| Literature Prior | `0.958759` |
| Native | `0.976555` |

Literature improved over Uniform by `+0.052653`, showing that the source-derived
probability changed the intervention strength and produced a useful effect.
However, Literature remained `-0.017796` below Native.

## Failure Mechanism

The Native method already encoded most of the proposed Z2 symmetry through
pair correlations, absolute values, and even moments. A public-only diagnostic
confirmed that adding sign-flip averaging to the Native scores did not leave
meaningful headroom: ROC-AUC changed from `0.976555` at weight `0` to
`0.976392` at `0.25` and `0.975706` at `0.5`.

The failure is therefore not evidence that the literature probability was
inactive. It is evidence that the selected property overlapped the Native
representation. More prompting cannot repair that mismatch.

## Consequence For The Next Benchmark

A new task may enter an agent experiment only after a public-only owner screen
establishes all three conditions:

1. the source-backed property is not already implemented by the Native method;
2. applying the property to the Native method changes a concrete action or
   representation; and
3. Native plus the property has measurable room to improve over Native alone.

This screen selects a task, not an agent hypothesis. The treatment remains a
single frozen property probability conditioning an otherwise open first
hypothesis, with no candidate set, reranking, online update, or hidden feedback.
