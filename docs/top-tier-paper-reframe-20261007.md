# Top-tier paper reframe

## Central question

When does prior material improve an agent's decision policy rather than merely
change its first action, delivery rate, or target convention?

## Thesis

Prior material is useful only when it changes a live search decision, expands or
improves candidate coverage under a fixed validation budget, and remains
defeasible under target feedback. Source success alone is insufficient: the
relevant unit is decision-policy transfer, not context quantity.

## Main contribution

The paper contributes an auditable decomposition of prior value and a set of
falsifiable boundary conditions. It separates target agreement, realization,
delivery, search policy, recovery, and endpoint utility. It then shows that
source material can strongly change search concentration while producing only a
small and mixed endpoint effect, and that a deterministic same-budget rule can
outperform the language-model selector. This is a stronger and more honest
contribution than claiming a universal EGAB gain.

## Evidence hierarchy

1. **Main evidence: PMLB transfer.** Four source and twelve target regression
   datasets, fixed candidate registry, two target splits, two models, three
   material arms, and a fixed two-candidate budget. This is the only cohort that
   jointly measures prior-induced search policy and an independent target
   endpoint across multiple target tasks.
2. **Mechanism diagnostics: information-deficit, closed-menu, open-prior, and
   competing-report cohorts.** These establish target-gap repair, harm
   prevention, boundary-label nulls, and target misfit. They are not estimates
   of general agent utility.
3. **Falsification boundary: condition-transfer cohort.** Conditional
   source material increases executable delivery in an abstract representation,
   but the correctness gain disappears after conditioning on valid delivery.
4. **Replication boundary: Matbench-derived endpoint.** Only one of four
   revision draws is common-valid and the early development gain is not
   replicated. This identifies the realization/delivery bottleneck.

## Main claims and exact support

| Claim | Evidence | Status |
|---|---|---|
| Full source comparisons change search policy | DeepSeek first histogram proposal 17/48 to 48/48; candidate coverage and search-gap decomposition | Supported locally |
| Source comparisons have a small finite-corpus endpoint advantage over no report | DeepSeek F-N normalized-MAE -0.003561, 5/12 wins, 5 ties, 2 losses | Descriptive finite-corpus result |
| Prior material is not automatically useful | Fixed forest/SVR same-budget rule 0.300441 beats DeepSeek F 0.302568 | Supported on this corpus |
| Target fit matters more than boundary wording | Factorial, open-prior, competing-report diagnostics | Supported locally |
| Conditional material can be delivery-only | 480-cell condition transfer: positive H1-H0 correctness differences equal delivery differences | Supported locally |
| A general EGAB method gain is established | No matched adaptive multi-task study | Not established |

## Main paper structure

1. **Introduction:** state the policy-transfer problem and the failure of final
   score as a sufficient endpoint.
2. **Formal decomposition:** define policy change, candidate coverage, search
   gap, selection gap, delivery, and endpoint utility.
3. **PMLB transfer:** present protocol, frozen budget, policy changes, endpoint
   table, deterministic baseline, and decomposition.
4. **Boundary diagnostics:** compress the four diagnostic cohorts into one
   section with a single table of positive, null, and harmful cases.
5. **What counts as effective prior:** derive target, alternatives,
   discriminator, check, update, and cost fields.
6. **Limitations:** authored diagnostics, finite corpus, incomplete GLM
   coverage, no adaptive EGAB validation, and PDE benchmark admission gate.

## Material that belongs in the supplement

Full prompt text, all raw per-cell tables, Wilson/Newcombe intervals, the
condition-transfer 480-cell result, Matbench execution audit, PDEAgent-Bench
admission/execution gate, and all historical development cohorts.

## Claims prohibited in the revised paper

Do not claim universal structured-prior efficacy, autonomous-agent improvement,
cross-task generalization, internal anchoring/trust/attention mechanisms, or a
completed adaptive EGAB study. Do not pool authored diagnostic tasks with PMLB
endpoints or use incomplete GLM contrasts as full-corpus estimates.

## Required title and abstract emphasis

The title should foreground prior-material fit and policy transfer. The abstract
must contain the finite-corpus effect, the stronger deterministic baseline, and
the delivery/realization boundary. The final sentence must state that the study
identifies conditions and failure modes rather than validating a universal
briefing method.
