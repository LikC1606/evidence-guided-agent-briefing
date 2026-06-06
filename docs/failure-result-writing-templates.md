# Failure Result Writing Templates

This document pre-writes conservative interpretations for weak, mixed, proxy-only, or failed EGAB runs. It protects the paper from changing the claim after seeing results.

The fixed claim is warm-start efficiency and auditability, not guaranteed endpoint superiority.

## General Rule

Every negative or mixed result should preserve four facts:

1. whether the task is direct, proxy, or unavailable;
2. whether the artifact contract held;
3. whether the target was frozen before treatment aggregation;
4. whether the failure is endpoint, process, validity, or asset availability.

Do not turn a failed or proxy run into a hidden positive claim. A clean failure is still useful evidence about the boundary of pre-run priors.

## Template A: Verified Policy Loses To Free Text

Use when `FREE_TEXT_BRIEF` reaches the target earlier or has a better endpoint than `VERIFIED_POLICY_BRIEF`.

Safe wording:

> On this task, the structured verified-policy arm did not outperform the prose-only briefing arm. This indicates that the policy compilation step can over-constrain exploration or fail to preserve useful route flexibility. The result does not invalidate EGAB as a prior interface; rather, it separates the value of task-relevant briefing from the stronger claim that machine-checkable policy is always the best representation.

Required table evidence:

| Evidence | Source |
|---|---|
| Matched repeats | Per-repeat result table |
| Same evidence fingerprint | Artifact manifest |
| Policy read/compliance | Mechanism table |
| Target and censoring | Target-lock table |

Do not write:

- verified policy is generally superior;
- the task is a negative control unless it was declared before launch;
- free text is "unstructured EGAB failure" if it used EGAB evidence.

## Template B: No Arm Reaches Target

Use when `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` all miss the frozen target.

Safe wording:

> None of the matched arms reached the frozen target within the allocated budget. We therefore report the target metric as censored and interpret this block primarily through valid-submission, process, and AUC-over-budget signals. The result is inconclusive for target-reaching efficiency under this budget, but it remains informative about task difficulty and artifact compliance.

Required table evidence:

| Evidence | Source |
|---|---|
| Censoring flag | `target-metrics` output |
| Valid-run curation | Valid-run curation table |
| Budget equality | Run manifests |
| Process metrics | Mechanism table, if traces exist |

Do not lower the target after seeing treatment results.

## Template C: Endpoint Mixed, AUC Or Rounds Improves

Use when final endpoint is not clearly better but the treatment reaches target earlier or has better AUC-over-budget.

Safe wording:

> The endpoint result is mixed, but the warm-start metrics improve under the predeclared protocol. This pattern is consistent with EGAB's intended role: shaping early search rather than guaranteeing final dominance after a fixed budget. We therefore report the result as a search-efficiency gain with heterogeneous endpoint effects.

Required table evidence:

| Evidence | Source |
|---|---|
| Final endpoint | Endpoint summary |
| AUC-over-budget | Endpoint metrics |
| rounds-to-target | Target metrics |
| Paired deltas | Paired delta table |

Do not collapse this into a single "win" without describing the mixed endpoint.

## Template D: Proxy-Only Result

Use when a direct DeepScientist task package is unavailable and only a proxy or public-main track was run.

Safe wording:

> This row is a proxy validation, not a direct DeepScientist task-family result. It tests whether the EGAB artifact contract and warm-start protocol transfer to a related public or local task surface. Direct claims for the corresponding DeepScientist task family remain planned until the official or compatible task package is installed and run.

Required table evidence:

| Evidence | Source |
|---|---|
| Proxy label | Task-family mapping |
| Claim scope | Main warm-start table |
| Public-dev/proxy caption | Caption |
| Direct fields blank | Paper table |

Do not average proxy-only rows with direct rows as a single DeepScientist score.

## Template E: Direct Asset Unavailable

Use when a task family cannot be run because the direct or justified proxy asset is missing.

Safe wording:

> We leave this task-family endpoint row unfilled because the required direct or justified proxy asset was unavailable at execution time. This is an asset-availability limitation rather than evidence for or against EGAB on the task.

Required table evidence:

| Evidence | Source |
|---|---|
| Asset status | Task-family mapping |
| Handoff note | GPU run budget sheet |
| Claim status | Paper claim ledger |

Do not substitute `B4`, `B6`, `B8`, `T1`, or `T3` as the paper-facing task name.

## Template F: Artifact Contamination Or Exclusion

Use when a run reads a forbidden artifact, uses mismatched budget/backend, or otherwise violates the valid-run contract.

Safe wording:

> This run is excluded from primary aggregation because it violates the predeclared artifact or run-matching contract. We keep the run in the curation table and use it only as diagnostic evidence about operational failure modes.

Required table evidence:

| Evidence | Source |
|---|---|
| Exclusion reason | Valid-run curation table |
| Artifact exposure | Artifact mount manifest |
| Hash mismatch or forbidden read | Artifact audit |
| Aggregation exclusion | Endpoint and target metric inputs |

Do not delete failed or contaminated rows from the audit record.

## Template G: Search-Only Matches Or Beats Verified Policy

Use when `SEARCH_ONLY` is comparable to or better than `VERIFIED_POLICY_BRIEF`.

Safe wording:

> The diagnostic search-only arm matches or exceeds the verified-policy arm on this task. This suggests that retained task-relevant evidence is the dominant useful component in this setting, while policy compilation adds limited or negative value. EGAB still contributes an auditable evidence-prior interface, but this result does not support a policy-specific superiority claim.

Required table evidence:

| Evidence | Source |
|---|---|
| Shared evidence pool | Evidence fingerprint |
| Diagnostic-arm label | Run manifest and caption |
| Matched comparison | Paired delta table |

Do not use this diagnostic row as a direct replacement for the three-arm main result.

## Template H: Irrelevant Brief Helps

Use when `IRRELEVANT_BRIEF` improves over `NO_BRIEF` or approaches task-relevant arms.

Safe wording:

> The irrelevant-brief diagnostic reduces the strength of a task-specific prior interpretation. The result may indicate context-length, generic planning, or stochastic effects. We therefore downgrade task-specific EGAB claims for this block and report the diagnostic as a confound rather than a positive EGAB mechanism result.

Required table evidence:

| Evidence | Source |
|---|---|
| Token length or context size | Arm manifest |
| Diagnostic-arm table row | Main or appendix diagnostic table |
| Task-specific evidence absence | Irrelevant-brief artifact |

Do not claim task-specific evidence caused the improvement unless relevant arms separate from the irrelevant diagnostic.

## Template I: Downstream System Ignores The Brief

Use when logs show low brief-read, policy-read, or route-adoption rates.

Safe wording:

> The downstream system did not reliably read or use the supplied EGAB artifacts. Endpoint interpretation is therefore weak: the run mainly tests integration compliance rather than the quality of the prior itself. We report this as a process failure and treat endpoint differences as diagnostic.

Required table evidence:

| Evidence | Source |
|---|---|
| Brief-read and policy-read rates | Mechanism table |
| Route adoption | Route audit |
| Artifact mount correctness | Artifact contract output |

Do not infer that the prior was ineffective if the agent never consumed it.

## Template J: Evaluator Or Submission Pipeline Fails

Use when runs produce invalid submissions, evaluator crashes, or non-comparable outputs.

Safe wording:

> The run block is limited by evaluator or submission validity rather than by the briefing intervention. We report valid-submission rate and exclusion counts before endpoint metrics, and we do not use invalid outputs for primary endpoint aggregation.

Required table evidence:

| Evidence | Source |
|---|---|
| Valid-submission rate | Per-repeat table |
| Evaluator status | Run manifest and logs |
| Exclusion count | Valid-run curation table |

Do not impute endpoint scores for invalid submissions unless the benchmark defines an explicit penalty.

## Result-Section Checklist

Before writing any weak or mixed result, check:

- task family uses a real paper-facing name;
- proxy/internal labels appear only in `asset_label`, `proxy_track`, or caption fields;
- target was frozen before treatment aggregation;
- censored target failures are labeled;
- diagnostic arms are separated from primary arms;
- excluded runs remain visible in curation;
- endpoint, process, and artifact-compliance evidence are not conflated;
- claim ledger status remains `supported`, `planned`, `proxy-only`, or `unsupported` as appropriate.

## Paper Boundary

These templates are writing guardrails. They do not create evidence. They should be used only after the relevant run manifests, curation tables, target metrics, endpoint metrics, and artifact audits exist.
