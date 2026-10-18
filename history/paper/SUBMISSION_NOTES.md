# Submission notes

## Scope of the claim

This paper is a diagnostic analysis of prior-material use. Its strongest
empirical result is a finite-corpus, multi-target transfer study: full source
comparisons change search policy and modestly reduce target error, but do not
beat a fixed same-budget forest/SVR rule. The authored diagnostics and the
Matbench-derived replication are used to identify failure boundaries. The paper
does not claim a validated adaptive EGAB system, universal structured-prior
benefit, cross-task generalization, or a mechanism of internal anchoring.

## Reproducibility

The release contains frozen requests, response records, source hashes, fitted
prediction artifacts, scoring scripts, and a zero-call reconstruction command.
The reconstruction checks all six main tables and performs no model calls,
candidate execution, refitting, or network request. Rendered PDF manifests
record source, figure, dependency, HTML, and PDF hashes; both main and
supplement renders have zero printable-area overflow.

## Data and licensing boundary

The PMLB-derived numeric assets and the Matbench-derived task are retained with
their upstream provenance in the raw manifests and protocol documents. The
PDEAgent-Bench's initial environment gate was subsequently resolved in a native
DOLFINx runtime. Its README explicitly states CC BY 4.0; upstream assets are
not redistributed. The separate hardened seven-case screen is summarized in
Section 5.6 and Supplement S5.10, not pooled with the main tables or presented
as an unmodified official benchmark result. Its protocol ambiguously names two
primary endpoints; both are disclosed. Backend interventions are post-hoc
program diagnostics, not prospective agent baselines or evidence of general
prior superiority.

## Statistical interpretation

Dataset-level means and win/tie/loss counts describe this frozen corpus. Repeated
service draws are not independent datasets, and incomplete GLM delivery is not
imputed. Retrospective search-gap decompositions use unavailable final labels as
diagnostic bounds, not deployable policies. Condition-transfer and competing
report contrasts use separate generations and are not within-run transitions.

Pre-specifying validity does not eliminate treatment-dependent survivor
selection. Supplement S1.3 audits all four revision draws, their four validity
partitions, and planned-request policy loss under an explicit shared failure
cost. This cost defines an operational endpoint; it is not an imputed scientific
MAE. The common-valid quality contrast is descriptive, and equal delivery rates
do not imply identical survivor sets. The constructed selection counterexample
is explicitly labeled as analytical, not an additional model experiment.

## Remaining validation gap

A general EGAB method claim requires a new outcome-blind, matched multi-task
study with identical model, tools, feedback, budget, evaluator, and seeds across
native, prose, static-card, and adaptive arms. The current release explicitly
marks that study as not established rather than presenting development pilots as
confirmation.
