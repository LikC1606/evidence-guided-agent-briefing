# Cross-task executable-action/check ablation

This experiment tests whether post-solve verification adds value after the
agent already receives a task-specific executable repair. It reuses five frozen
failure states from the admitted PDE screen: three different PDE/API states
(`convdiff_low_pe`, `heat_high_freq`, and `poisson_variable_kappa`) and two
developmental states of `stokes_basic`. The two Stokes states are one task; the
other three are independent task identities.

For each state, both arms receive the same public case, API guide, failed
program, public execution feedback, and a researcher-authored action card that
names the concrete repair. The **A** arm receives only that action card. The
**AC** arm receives the same action card plus a common verification card asking
for a positive solver convergence result, finite solved values, exact output
shape and coverage, and rejection of synthetic fallback values. Two stochastic
repeats per state give 20 planned requests. Arm order is rotated within each
repeat and state. The provider, model, temperature, completion budget, and
retry policy are identical across arms.

The primary endpoint is validated recovery over the planned denominator: a
schema-valid proposal runs successfully, returns the required finite field and
shape, and passes the frozen held-out relative-L2 threshold for its task. The
hidden reference is opened only after all requests. Secondary endpoints include
schema delivery, public finite delivery, completion finish reason, actual error
class, token use, and action/check compliance in the returned decision note and
check plan.

The action cards necessarily differ across PDE families because the executable
repair is task-specific. Therefore A versus AC is a within-task check ablation,
not a test of one universal prior. The cohort remains conditional on five
states, one model, two repeats, and researcher-authored cards. It cannot support
a general EGAB success rate.
