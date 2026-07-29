# EGAB Fresh GeneNetWeaver V1 Protocol

Status: `scientific_protocol_frozen_before_formal_target_generation`

## Purpose

Test whether one source-grounded task-start probability improves open scientific
agents on newly generated directed-network inference tasks. The prior changes
hypothesis generation only. It supplies no candidate set, algorithm menu, or
online update.

## Benchmark

GeneNetWeaver 3.1 generates five fresh 100-node networks from frozen E. coli or
yeast source graphs. Case 1 is permanently excluded for feasibility, case 2 is
the only public-feedback network, and cases 3-5 remain hidden until both public
framework gates pass. The task exposes a 100 by 100 anonymous multifactorial
steady-state expression matrix and requires a complete directed edge ranking.

The baseline is symmetric absolute Pearson association. AUPRC is primary and
AUROC is secondary. Each candidate gets 60 CPU seconds per case.

## Treatment

The single factor asks whether nonlinear target-conditional response structure
contains directed-interaction information beyond linear effects. Literature
probability is `0.923076923077`; the matched Uniform arm uses `0.5`. Evidence
and factor wording are shared where required. The four arms are Native,
Evidence-only, Uniform prior, and Literature prior.

The factor is frozen before round 1 and never updated. A Literature hypothesis
that uses it must state an implementation-complete task mapping. The
implementation agent cannot reread evidence or infer missing fields.

## Experiment

DeepScientist runs first, followed by AutoResearch only if the predeclared
public gate passes. Each framework uses three paired replicates and three rounds
per arm through local Codex with `gpt-5.6-terra`, medium reasoning. Controller
validation is public-only; hidden evaluation is blocked until both framework
gates pass.

Primary endpoint is paired Literature minus Uniform round-1 candidate AUPRC.
The three-round best-so-far AUPRC area tests persistence. Literature versus
Native and Evidence-only are secondary system comparisons.

## Gate

To advance, Literature must improve mean paired round-1 AUPRC by at least
`0.02`, win at least two of three replicates, produce no invalid artifacts, use
or materially modify the factor in at least two round-1 hypotheses, and pass
exact source/task mapping review whenever the factor is used. Failure stops the
next stage; it does not trigger task or prior redesign.

The complete machine-readable contract is
`docs/egab-gnw-fresh-v1-protocol.json`.
