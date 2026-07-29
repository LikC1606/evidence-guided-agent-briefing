# EGAB Open-Hypothesis Prior Re-ranking (Legacy Diagnostic)

> Superseded for all new main experiments by
> `2026-07-14-egab-open-prior-policy.md`. This protocol freezes a finite sample
> of three routes and therefore tests shortlist reranking, not prior-conditioned
> generation over an open hypothesis space. It is retained only to reproduce
> the July 14 pilot and must not be used as evidence for the main paper claim.

## Research Claim

The hypothesis space is open and potentially infinite. EGAB does not enumerate
that space. A downstream research agent proposes a finite Monte Carlo sample
from its native proposal process, and EGAB supplies bounded prior information
only when choosing among that sample.

Let `X` be the native agent information, `E` the retrieved task-local evidence,
and `U_i` the utility of native candidate `i`. The ideal selectors are

`a_N = argmax_i E[U_i | X]`

and

`a_E = argmax_i E[U_i | X, E]`.

The value-of-information inequality gives

`E[max_i E[U_i | X, E]] >= E[max_i E[U_i | X]]`.

The inequality is strict when `E` contains information not already present in
`X` and changes the best action with positive probability. This result does not
guarantee that an approximate retrieval system is informative. The experiment
must separately test prior calibration and downstream utility.

## Minimal System

Each round uses two downstream model calls.

1. Before any treatment artifact is mounted, the agent generates exactly three
   native hypotheses and gives each a native expected-utility score in `[0, 1]`.
2. The controller freezes `native_hypotheses.json` and its canonical hash.
3. The second call sees the frozen candidates and either a neutral control
   packet or task-local evidence. It assigns every existing candidate one
   `prior_score` in `[-1, 1]`.
4. Selection uses the frozen rule
   `final_score = native_score + 0.2 * prior_score`.
5. The registered hypothesis must equal one original native hypothesis. The
   controller rejects any added, deleted, renamed, or rewritten candidate.

The Native arm uses the same interface with all prior scores fixed to zero.
Evidence absence or mismatch produces a zero score, not candidate exclusion.

## Frozen Artifacts

- `native_hypotheses.json`: three native hypotheses plus native scores
- `prior_scores.json`: one bounded score per exact native candidate ID
- `prior_selection.json`: candidate hash, fixed weight, component scores, and
  whether the prior changed the native top rank
- `hypothesis_registration.json`: one unchanged object copied from the native
  candidate file

The round manifest binds all four artifacts. `treatment_candidate.json` is not
part of this protocol.

## Hard Invariants

- The treatment is unavailable during candidate generation.
- EGAB never creates, deletes, rewrites, or filters a candidate.
- Prior score IDs exactly equal native candidate IDs.
- The prior weight is fixed at `0.2` before endpoint evaluation.
- Native prior scores are all zero.
- The selected registration is recomputed by the controller.
- The evidence snapshot and evaluator remain frozen for counted runs.

## Deliberate Non-goals

This first system does not perform online posterior updates, learn the prior
weight, build an industrial vector database, or solve unrestricted semantic
matching. The same frozen initial evidence can score newly proposed candidates
on every round without becoming an online Bayesian optimizer.

## Minimal Evaluation

The causal selection experiment forks the same native candidate sample into
Native, EGAB, and shuffled-evidence selectors. Execute all three candidates on
fast tasks to measure top-1 hit rate and simple regret. The end-to-end
experiment runs the selected candidate for a fixed number of rounds and reports
best utility, utility AUC, and rounds to target.

Required mechanism checks are:

- candidate hash equality before treatment;
- positive association between prior score and realized candidate utility;
- lower simple regret for EGAB than Native;
- no comparable gain from shuffled evidence;
- acceptable end-to-end utility or AUC gain under matched budgets.

The earlier two-claim candidate-injection pilot is retained only as a negative
diagnostic for route domination.
