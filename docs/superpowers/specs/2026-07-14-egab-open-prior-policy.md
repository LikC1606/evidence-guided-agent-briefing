# EGAB Open Prior Policy

## Research Claim

EGAB provides uncertain, task-local mechanism beliefs before a research agent
chooses its first route. It does not enumerate routes, construct a shortlist,
or select an action for the agent. The downstream hypothesis space is the full
set of task-contract-compliant natural-language hypotheses and programs and is
therefore open and potentially infinite.

Let `q0(h | x)` be the native research agent's proposal policy for task context
`x`. Let a frozen evidence package `K` induce a positive, finite weighting
function `wK(h)` over any hypothesis `h` in that open space. The idealized
prior-conditioned policy is

`qK(h | x) = q0(h | x) wK(h) / E_q0[wK(H)]`.

For binary endpoint success `Y(h) in {0, 1}`,

`E_qK[Y] - E_q0[Y] = Cov_q0(Y, wK) / E_q0[wK]`.

This identity requires neither a finite route set nor candidate enumeration.
It gives a falsifiable condition rather than a free improvement guarantee:
EGAB helps exactly when its induced relative weight is positively associated
with successful routes under the native proposal distribution.

The implemented LLM policy is an approximation to this idealized reweighting:
the same downstream model receives the mechanism packet before its first route
proposal. The paper must not claim that prompt conditioning exactly samples
the mathematical `qK`. The shuffled-prior arm and endpoint experiment test
whether the approximation has the predicted positive association.

## Prior Object

The prior is defined over uncertain mechanisms, not routes. Each mounted claim
contains:

- a mechanism statement;
- task applicability or confidence;
- scope conditions and a predicted observation;
- exact evidence locators;
- capability and edit guards when available.

At most two claims are mounted in the minimal system. They are advisory. The
agent may adopt, modify, merge, reject, or ignore them and may propose any other
route allowed by the task contract. Claim count is a communication budget, not
the support of the hypothesis distribution.

## One-Round System

Each arm makes one downstream research-agent call.

1. Freeze the task, baseline, evaluator, model, token limit, and source package.
2. Mount the arm packet before route generation.
3. Let DeepScientist or AutoResearch freely propose exactly one testable
   hypothesis and write `hypothesis_registration.json` before editing.
4. Write `open_prior_policy_trace.json` to record whether mounted claims shaped
   the route. The trace cannot contain candidate, ranking, or selection fields.
5. Implement the route within the normal task edit surface.
6. Run controller-owned public validation and the frozen endpoint evaluator.

There is no `native_hypotheses.json`, `prior_scores.json`,
`prior_selection.json`, candidate hash, route menu, or treatment candidate.

## Experimental Arms

- `NATIVE`: an empty control packet is present at startup.
- `EGAB_PRIOR` (implementation label `STATIC_EGAB`): the task-local mechanism
  packet is present before the first proposal and remains fixed.
- `SHUFFLED_PRIOR` (current implementation label `SHUFFLED_DYNAMIC`): a
  provenance-preserving but task-mismatched packet of the same size is present.

The shuffled package must be compiled for its declared source task. Its claim
statements, predictions, scope, and evidence locators are preserved when the
packet is mechanically bound to the target run. Recompiling irrelevant sources
into target-specific claims is treatment leakage, not a shuffled control, and
invalidates the comparison. The arm manifest binds equal canonical hashes for
the source and mounted claim rows and records `semantic_rewrite: false`.

Every arm starts from an independent copy of the same baseline. Model,
reasoning effort, wall-clock limit, token budget, public validation, endpoint
budget, and number of calls are matched. Routes are intentionally not shared:
the estimand is the effect of the prior on the open proposal policy.

## Minimal 0/1 Evaluation

For one bounded run, define success before execution:

`Y = 1` iff the run is valid and improves the frozen primary metric by at least
the preregistered threshold `delta`; otherwise `Y = 0`.

Primary quantities are:

- paired success-rate difference, `EGAB_PRIOR - NATIVE`;
- paired win/loss/tie counts on the continuous endpoint metric;
- shuffled-prior success-rate difference;
- orchestration and invalid-run rates reported separately.

Secondary mechanism checks are:

- prior-use rate from the open policy trace;
- evidence-linked versus independent-route success;
- route-family diversity across seeds;
- endpoint gain as a continuous effect size with bootstrap confidence interval.

A two-seed canary tests plumbing only. A counted pilot needs at least ten paired
seeds per task; a paper claim requires multiple fast tasks and enough paired
seeds for uncertainty intervals. Failed runs are never silently repaired or
converted into endpoint failures.

## Hard Invariants

- The packet is visible before the first route is proposed.
- No controller artifact enumerates legal routes.
- The task contract alone defines the legal edit space.
- The same downstream model receives matched budgets in every arm.
- The agent can explicitly reject the prior without protocol failure.
- Source evidence and evaluator remain frozen for counted comparisons.
- Initial-prior experiments do not update beliefs from current-run endpoints.

## Legacy Diagnostic

The earlier three-candidate reranking protocol is retained only to reproduce
the July 14 pilot and its failures. It estimates shortlist selection quality,
not the effect of a Bayesian prior on open scientific proposal generation, and
must not be used for the main paper claim.
