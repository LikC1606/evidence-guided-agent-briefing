# EGAB Benchmark Reselection

Date: 2026-07-22

## Decision

Use the official **DREAM4 InSilico Size100 Multifactorial** gene-regulatory
network challenge as the next EGAB candidate. Do not launch treatment until its
frozen V12 prior passes the existing two-factor admission gate.

This is a better first test than another generic prediction task. The agent must
produce an unrestricted ranked directed graph from small expression matrices,
while public benchmark-family sources provide strong pre-outcome information
about nonlinear regulation, biological topology, hidden state, and noise. Those
facts can change mechanism choice without revealing any target network edge.

## Evidence

- [Bioconductor DREAM4 data](https://github.com/bioc/DREAM4) contains five
  independent 100-gene networks, the expression matrices, challenge
  description, and separable gold-standard graphs.
- [DREAMTools D4C2](https://github.com/dreamtools/dreamtools/tree/master/dreamtools/dream4/D4C2)
  supplies the official challenge interface and scoring implementation.
- [GeneNetWeaver](https://github.com/tschaffter/genenetweaver) is the benchmark
  generator. Its open paper has 584 OpenAlex citations:
  [Schaffter et al., 2011](https://doi.org/10.1093/bioinformatics/btr373).
- The DREAM network-inference study has 1,794 OpenAlex citations:
  [Marbach et al., 2012](https://doi.org/10.1038/nmeth.2016).

The official challenge description states that the hidden networks were drawn
from E. coli and yeast regulatory networks, contain directed cycles but no self
loops, use detailed kinetic regulation with independent and synergistic effects,
and add stochastic plus mixed normal/lognormal measurement noise. These are
family-level source facts, not target edges or endpoint results.

## Why It Ranks First

| Candidate | Strong task prior | Native novelty | Fast rounds | Objective hidden score | Decision |
|---|---|---|---|---|---|
| DREAM4 Size100 Multifactorial | High | Medium-high | High | High | Select |
| Tennessee Eastman process | High | Medium-high | Medium | High | Second domain after pilot |
| CWRU bearing diagnosis | High | Medium-low; FFT is obvious | High | Medium; leakage-prone splits | Reserve |
| CausalBench | High | High | Low; over 200k samples | High | Real-data follow-up |
| LLM-SRBench | Low for synthetic target-specific literature | Medium | Low-medium | High | Reject for EGAB pilot |

Unlike FD004, the DREAM4 generator sources establish properties of the exact
benchmark family, so at least two probabilities can be meaningfully non-neutral.
Unlike the full DREAM4 intervention task, the multifactorial subchallenge does
not expose an obvious knockout-effect route that a Native agent can recover
immediately.

## Feasibility Probe

Network 1 was used once as a controller-only scout and is excluded from future
treatment evidence. The probe pairs the Bioconductor multifactorial expression
matrix with DREAMTools' `100_multifactorial` gold graph for the same network.
Reading the matrix, fitting 100 small ExtraTrees models, and scoring 9,900
directed edges took `5.217` seconds on the local CPU. Edge prevalence was
`0.017778`. Absolute Pearson association reached AUPRC `0.110314` and AUROC
`0.738609`; ExtraTrees reached AUPRC `0.159739` and AUROC `0.738077`. This is not
an EGAB result; it establishes a fast, non-trivial baseline and confirms that
the benchmark leaves measurable headroom. Earlier intervention and blend
figures are excluded because those modalities belong to different target
graphs and are not comparable to this multifactorial subchallenge.

## Frozen Pilot Boundary

1. Exclude network 1 permanently. Use network 2 for public feedback and keep
   networks 3-5 owner-only.
2. Give the agent an anonymized matrix-to-ranked-edge interface. Do not expose
   `DREAM4`, `GeneNetWeaver`, gold graphs, source URLs, or benchmark results.
3. Let the controller use only pre-outcome benchmark-family metadata to retrieve
   the challenge description, GeneNetWeaver paper, and one independent source.
4. Require at least two source-robust, non-neutral, Native-novel,
   decision-separating factors. Rejection cannot alter the prior or threshold.
5. Only after admission, run AutoResearch for three seeds, four rounds, and all
   five V12 arms. Primary metric is best-so-far normalized AUPRC AUC; AUROC,
   final AUPRC, tokens, wall time, and invalid runs are secondary.
6. Replicate with DeepScientist only if Literature Prior beats both Native and
   Uniform on mean early AUC and at least two of three paired seeds.

If this controlled synthetic pilot passes, use CausalBench as real biological
follow-up and Tennessee Eastman as the second scientific domain.

## Frozen Result

The hash-closed `snapshot_clean_v2` passed source, evaluator-binding, file-set,
and agent-leakage audits. The frozen absolute-Pearson baseline reached public
AUPRC `0.147835` and mean hidden AUPRC `0.152302` across networks 3-5; all four
owner cases were valid.

V12 compiled three source-robust, decision-separating factors with probabilities
`0.568107`, `0.642263`, and `0.547946`. The blind Native first hypothesis chose
target-wise regularized conditional regression with standardized coefficients.
Only the second factor passed the `0.6` probability gate, and it partially
overlapped that Native mechanism. The independent admission audit therefore
found zero eligible factors. Finalization recorded `rejected`, generated no
treatment arms, and consumed no treatment outcomes. DREAM4 remains useful as a
clean benchmark implementation, but it is not an admitted EGAB main experiment.

## Tennessee Eastman Follow-up

The second-domain follow-up used the Braatz closed-loop Tennessee Eastman data
at commit `0643318858ce7c87292bd59820b459e12a13d009`. Faults 1, 3, and 9 were
permanently excluded after feasibility scouting. Faults 2, 8, 14, 16, 20, and
21 formed the public split; the remaining twelve non-scout faults formed the
owner-held split. The task used normal-only training, whole trajectories,
anonymous variables and case IDs, and trajectory-macro AUROC as the primary
metric.

The hash-closed `snapshot_clean_v1` passed source, split, onset-label,
file-set, agent-leakage, and evaluator-binding audits. The frozen PCA
reconstruction baseline reached public AUROC `0.923382` and hidden AUROC
`0.913686`; one hidden trajectory remained difficult at `0.594523`.

V12 compiled probabilities `0.530562` for nonlinear normal geometry,
`0.628367` for temporally dispersed deviations, and `0.664859` for stochastic
measurement noise. The last factor failed source robustness, while the first
was neutral under the frozen `0.6` gate. Native independently selected
one-step temporal-innovation Mahalanobis scoring, partially overlapping the
only robust non-neutral factor. Independent admission therefore found zero
eligible factors. Finalization recorded `rejected`, generated no treatment
arms, and consumed no treatment outcomes.
