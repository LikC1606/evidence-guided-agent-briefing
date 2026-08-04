# MULTIV1 Prior Use Protocol

Use this protocol after a MULTIV1 portfolio has been compiled and before a
downstream agent edits the task method.

## Semantics boundary

A MULTIV1 candidate is a frozen belief about a latent task condition. It is not
an algorithm, feature family, model, action value, or ensemble coefficient.
Prior probabilities compare support for scientific propositions. They do not
measure the expected endpoint value of implementations.

Do not:

- average predictions in proportion to prior probabilities;
- implement all candidates at once;
- assume that more candidates imply a broader model;
- replace a better incumbent with a worse candidate to preserve portfolio
  balance;
- update the frozen probabilities from current-run endpoint feedback.

## Candidate-use ledger

Before the first counted round, create one row per operational comparison
class with:

- candidate IDs in the class;
- shared and unique observable implications;
- the smallest task-visible diagnostic or method change that separates the
  class from alternatives;
- the expected observation under each live candidate;
- a rejection condition;
- estimated cost and compatibility with the current incumbent.

Group candidates when the same feasible task change and the same expected
observation would test them. If no candidate has a unique observable
implication, abstain from multi-prior treatment and use the evidence-only
context instead.

## Round policy

1. Start from the same baseline and controller used by every ablation arm.
2. Choose one discrimination-efficient route, preferring a route that tests
   several live candidates without combining their implementations.
3. Run one valid evaluation and archive the method, score, candidate class,
   and observed implication.
4. Compare against the incumbent. Promote only a strict improvement under the
   unchanged metric contract; otherwise retain the incumbent and record the
   result as negative evidence.
5. Choose the next route from task-visible evidence and remaining uncertainty.
   Do not modify the frozen startup portfolio.
6. Test a merged implementation only after separate rounds indicate that two
   mechanisms are complementary rather than redundant.

The final result is the best valid incumbent, not the last attempted route.

## Matched-ablation boundary

Use the same route-generating agent/controller in every arm. Do not preassign
`NO_PRIOR`, `UNIFORM_PRIOR`, or MULTIV1 to different feature/model schedules.
Freeze prompts, evaluator, seed handling, round budget, timeout, dependencies,
and incumbent policy before execution. Record raw round results and
best-so-far results separately.
