# PriorBench V7 Property-Prior Mechanism Pilot

## Question

Does the frozen source-derived `Beta(11,4)` task-start prior predict an
empirically measured task property better than a `Beta(1,1)` control?

This pilot tests the Bayesian prior directly. It does not test downstream agent
utility or external benchmark generalization.

## Population

Use a complete balanced factorial over the four Boolean generator families
that existed before the V6 result: XOR2, parity3, multiplexer, and additive
threshold. Generate eight fresh deterministic datasets per family from a new
namespace, for 32 tasks total. Do not assign latent states, sample generators
from prior probabilities, select tasks by visible or hidden outcomes, or remove
tasks after freezing.

## Truth

For each task, run the same budget-matched property diagnostic used by the
source reference class:

- five fixed stratified splits;
- 96 training labels and 1,024 owner-held evaluation rows per split;
- one-hot logistic additive scorer;
- bounded ExtraTrees joint-sensitive probe;
- property true iff mean joint ROC-AUC gain is at least `0.01`.

Generator names are strata, not property labels.

## Comparison

- Literature: frozen source probability `P(true) = 11/15`.
- Uniform: `P(true) = 1/2`.
- Primary endpoint: mean Brier score over the 32 measured states.
- Secondary endpoint: mean binary log loss.
- Report the predictive Bayes factor and generator-stratified property rates.

## Gate

Pass only if all 32 tasks are valid, both property states occur, Literature
improves Brier by at least `0.02`, and Literature has lower log loss. Freeze all
task files and hashes before computing any property state or endpoint.

If the gate passes, design a small unrestricted-agent secondary pilot. If it
fails, stop and revise the reference class. Do not start DeepScientist from this
mechanism pilot alone.
