# Cross-task executable-action, checks, and interface-contract ablation

This experiment tests whether the failure in the preceding action/check cohort
came from a missing delivery contract rather than from missing numerical checks.
It reuses five frozen failure states from the admitted PDE screen: three task
identities (`convdiff_low_pe`, `heat_high_freq`, and `poisson_variable_kappa`)
and two developmental states of the same `stokes_basic` task.

Each state receives the same public case, API guide, failed program, public
execution feedback, and task-specific executable action card. The three arms
are:

- **A**: action card only;
- **AC**: action card plus the prior generic post-solve verification card;
- **AK**: action card plus a compact exact delivery contract spelling out the
  input type, the list-valued `agent_knobs` edge case, the required `solver_info`
  keys, and the exact output shape.

Two stochastic repeats per state give 30 planned requests. Arm order is rotated
within each repeat and state. Provider, model, temperature, completion budget,
runtime, and no-retry policy are fixed before requests. The primary endpoint is
validated recovery over the planned denominator: schema-valid proposal, public
finite execution, and the frozen held-out relative-L2 threshold. Secondary
endpoints are schema delivery, finite delivery, interface-contract failures,
solver errors, finish reason, and token use.

The experiment estimates a narrow within-state contrast. It does not provide a
general EGAB success rate: the cohort has five frozen states, one model, two
repeats, and researcher-authored action and contract cards.
