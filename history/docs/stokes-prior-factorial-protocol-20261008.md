# Stokes prior-component factorial

This follow-up separates the components confounded in the root-cause prior
campaign. It uses the same two failed source programs and the same numerical
observer, but freezes a single completion budget and four optional-material
conditions:

- **N**: no optional card;
- **B**: backend fact/action only (`MUMPS` and its PETSc option);
- **D**: root-cause diagnosis only (factorization failure before sampling),
  without naming a backend option;
- **R**: matched root cause, backend action, and explicit post-solve checks.

All arms receive the same original code, public case, API guide, baseline KSP
and finiteness observations, and the same contract to return a concise JSON
proposal. The provider uses `deepseek-flash`, temperature 0.6, a fixed 24,576
completion-token limit, and no length expansion or retries. Prompts require a
compact decision note and check plan so an arm cannot gain by emitting unlimited
solver-search prose.

The design has two developmental source states, three stochastic repeats, and
four arms: 24 planned requests. The states are two code versions of one Stokes
task, so this is a component-ablation experiment, not independent-task
generalization. Within each state and repeat, the four arms use a rotated order.
No proposal is retried or operator-edited.

The primary outcome is the same validated numerical recovery gate used in the
previous campaign: schema-valid `solve`, observed positive KSP convergence,
finite solved vectors, complete finite `Function.eval` coverage, agreement
between observed samples and returned field, boundary RMSE at most 0.05, and
held-out relative L2 at most 0.01. Secondary outcomes include schema and finite
delivery, actual backend, completion finish reason, token use, source edit
fraction, and matched recovery contrasts.

The factorial interpretation is limited. The baseline runtime diagnostics already
expose the failure signature to every arm, so D measures the value of an
explicit diagnostic framing and B measures the value of an executable backend
cue on top of those observations. R additionally bundles validation guidance.
Cards are researcher-authored and not length-matched semantic paraphrases.
Results remain conditional on one PDE task, two source states, one model, and
three uncontrolled repeats.
