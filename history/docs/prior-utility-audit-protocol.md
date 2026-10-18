# Prior Utility Audit (PUA) protocol

This protocol is the methodological artifact of *When Does Prior Material Help
an Agent?* It is an audit contract, not a prior-construction algorithm. It is
registration-ready for future studies; the current paper applies it as a
zero-call synthesis to already frozen cohorts and preserves each planned
denominator.

## Required registration

For each prior arm, freeze:

1. the unresolved task fact or decision (`gap`);
2. the legal alternatives and the action that the material may change;
3. the observable discriminator between alternatives;
4. the public check and its raw output schema;
5. the update or fallback after a failed check;
6. a no-material control and, where applicable, a deterministic
   same-information policy;
7. the endpoint scorer, validity rule, token/output budget, and split;
8. the operational cost of an undelivered endpoint, its sensitivity range,
   and the task eligibility rule defined before treatment.

The prior cannot contain the target answer, hidden test labels, or evaluator-only
information. A public check may be available after an action, but its result is
not counted as evidence that the pre-action prior was useful.

## Three gates

| Gate | Estimand | Pass condition | Required control |
|---|---|---|---|
| G1, gap | Target information | The no-material or omitted-fact control fails or leaves the registered fact unresolved. | Counterbalanced target or omitted-fact control. |
| G2, leverage | Decision policy | The prior changes a registered consequential action while preserving a legal alternative. | Frozen action registry and first-decision trace. |
| G3, utility | Endpoint accounting | The declared endpoint improves after delivery and interface controls, with planned-request policy loss and common-valid quality distinguished. | Complete planned denominator, declared failure cost, paired quality scorer, and same-information deterministic rule. |

The gates determine the mechanism label: `redundant`, `descriptive`, `misfit`,
`realization`, `delivery`, or `endpoint-null`. G1 and G2 outcomes do not filter
the primary endpoint cohort. A delivery-mediated operational improvement can
be useful even when scientific-quality inference is unresolved. A pass at G3
is local to the frozen task family and does not imply cross-task generalization.

## Conditional utility estimand

The target, budget, evaluator, validity rule, and task eligibility must be
frozen before treatment and scoring. Freezing the validity rule does not fix
which outputs satisfy it: realization and delivery are treatment-dependent.
An arm-specific valid-output contrast compares different survivor sets. A
common-valid saved-output contrast is also descriptive; shared draw labels
on separate stochastic calls do not identify the causal always-valid stratum
`V(1)=V(0)=1`. Equal marginal delivery does not imply equal survivor membership.

Report scientific quality on the exact matched common-valid set. If that
denominator is too small, report `utility-unresolved` for scientific quality
and retain the earlier gate labels. This does not prevent reporting an
operational endpoint on the complete planned set.

For an explicit common operational failure cost `c`, define request policy
loss as the scientific loss when an evaluable output is delivered, and `c`
otherwise. Let `S` be the sum of valid losses and `m` the number of undelivered
endpoints. The descriptive planned-request contrast is

`Delta_all(c) = (S_P - S_N)/n + (m_P - m_N)c/n`.

`c` is a declared operational cost, not an imputed scientific score. Report the
four validity partitions (both, prior-only, baseline-only, neither) and cost
sensitivity; arm-specific costs require their own declared sensitivity rule.
Raw MAE is unbounded, so invalid records yield no finite assumption-free bound
for scientific quality. The current audit is retrospective, not a newly
registered causal study. See Supplement S1.3 and Frangakis and Rubin (2002),
https://pmc.ncbi.nlm.nih.gov/articles/PMC4137767/, Sections 2--3.

## Required report

Report every planned request, including invalid, empty, length-terminated,
transport-unknown, and extraction-changed records. Give gate-level counts,
common-valid denominators and partitions, paired artifact quality, planned-request
policy loss and failure-cost sensitivity, the deterministic-rule contrast,
and the exact frozen hashes. Do not pool repeated calls, directions,
overlapping windows, or artificial perturbations as independent task families.

## Zero-call release check

For the current paper, run:

```sh
python paper/analysis/check_prior_utility_audit.py
```

The checker verifies that the canonical manuscript states the three gates and
their controls, that six main evidence tables are reconstructed, that the
claim ledger records the bounded PUA claim, and that the release explicitly
states the universal-efficacy non-claim. It makes no model calls, fits, or
candidate executions.
