# Paper Claim Ledger

This ledger separates claims that are supported, planned, proxy-only, or unsupported. It is a writing guardrail for the current EGAB paper package.

## Status Labels

| Status | Meaning |
|---|---|
| `supported` | The repo has matched evidence, protocol evidence, or implemented artifacts sufficient for the claim as worded. |
| `planned` | The claim requires future matched GPU or API runs before it can appear as an empirical result. |
| `proxy-only` | The claim may be made only for an explicitly labeled proxy track or process/auditability surface. |
| `unsupported` | The claim should not be made in the paper. |

## Claim Ledger

| Claim | Status | Required evidence | Safe wording |
|---|---|---|---|
| EGAB operationalizes pre-run human/literature insight as auditable artifacts. | supported | Method docs, policy IR, agent brief, artifact manifests. | EGAB is an auditable pre-run prior interface for autonomous research agents. |
| EGAB does not modify the downstream DeepScientist-style agent, evaluator, budget, or allowed edit surface. | supported as protocol | Artifact isolation contract and run manifests. | EGAB is mounted as a prior layer; endpoint claims require matched downstream configuration. |
| Warm-start efficiency is the primary empirical question. | supported as protocol | Target-lock templates and `target-metrics` CLI. | We test whether an arm reaches the same cold-start target in fewer rounds, time, or cost. |
| Direct DeepScientist validation covers Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection. | planned | Direct task packages or official/compatible assets plus matched runs. | These are the paper-facing task families for planned/direct validation. |
| `T1` is Agent Failure Attribution. | proxy-only / unsafe if unqualified | Direct mapping document. | `T1` is only a partial public-main reasoning/engineering proxy for Agent Failure Attribution. |
| `T3` is one of the three DeepScientist paper tasks. | unsupported | N/A | Do not write this. `T3` is process proxy evidence only. |
| Public-dev or package evaluator scores are official hidden leaderboard results. | unsupported | Official hidden replay would be required. | Public-dev scores are not official hidden-replay results unless stated and documented. |
| EGAB universally improves final endpoint score. | unsupported | Would require broad matched evidence across tasks. | Endpoint gains are task-dependent; the paper focuses on warm-start efficiency and auditability. |
| A literature-derived sampled startup state improves held-out performance on fresh GNW. | supported, bounded | Frozen public method selection, three preregistered hidden GNW cases, and matched Uniform/Literature estimands in both frameworks. | On the frozen fresh-GNW block, the Literature prior improves held-out AUPRC by `+0.015810` in DeepScientist and `+0.015816` in AutoResearch. |
| The fresh-GNW gain follows the proposed sampled-state mechanism. | supported, bounded | Positive discordant stratum, near-zero shared-state controls, and positive leave-one sensitivity checks. | `97.0%` to `99.5%` of the weighted hidden effect comes from the stratum where the priors sample different startup states. |
| A literature-derived sampled startup state has positive expected hidden utility on frozen Glider dynamics. | supported, bounded | Frozen 24-method plan, one-shot owner-only hidden evaluation, and preregistered natural-stratum estimator in both frameworks. | On frozen Glider dynamics, the Literature prior improves natural-stratum-weighted hidden NMSE by `+0.187788` in DeepScientist and `+0.202875` in AutoResearch. |
| The Glider result is robust to individual pair removal or improves most runs. | unsupported | All estimable leave-one-pair effects would need to remain positive and broader independent pairs would be required. | The passed gate establishes positive expected utility only; leave-one-pair ranges include small negative effects in both frameworks. |
| A literature-derived spatial-state prior improves frozen Hyperspectral hidden performance. | supported, bounded | Passed Pavia and Salinas public and hidden gates in both frameworks, with family-level leave-one-pair analysis. | The equal-task hidden balanced-accuracy effect is `+0.003514` in DeepScientist and `+0.009992` in AutoResearch; all family leave-one-pair effects remain positive, but one DeepScientist-Pavia task slice is negative. |
| The sampled-state effect has cross-family directional replication. | supported, bounded | Frozen hidden GNW, Glider, and Hyperspectral blocks in both frameworks, synthesized without pooling unlike metrics. | All `6/6` framework-benchmark family point estimates are positive across three hidden scientific families; this is descriptive directional evidence, not a population significance test. |
| A mismatched exclusive prior can harm an otherwise valid open agent proposal. | supported, bounded public failure | Complete 24-cell MoleculeNet AutoResearch public block with all audits valid and a failed frozen gate. | MoleculeNet has a `-0.007671` public family effect; the exclusive cross-endpoint representation prior failed and no hidden or DeepScientist run was opened. |
| C-MAPSS provides a confirmed multi-round EGAB result. | unsupported; mixed development only | Two public development replicates were completed, but the preregistered continuation gate failed. | Literature beat Native and Uniform in both two-round FD002 replicates, but Evidence-only beat Literature in one replicate; this is a mixed development signal, not confirmation. |
| The Salinas startup state improves two-round accepted-incumbent AUC over matched Uniform controls. | supported, bounded public development | Prospectively frozen v2 block with two fresh discordant pairs per framework and one-shot startup timing. | Literature minus Uniform is `+0.008893` in DeepScientist and `+0.011082` in AutoResearch; `3/4` pair effects are positive. The task was selected after positive one-round evidence, so this is a mechanism-to-trajectory bridge rather than new-task confirmation. |
| The Salinas multi-round block establishes superiority over Native in both frameworks. | unsupported; final gate failed | Both Literature-minus-Uniform and Literature-minus-Native means had to be positive in each framework. | DeepScientist passed, but AutoResearch Literature minus Native is `-0.004317`; Native independently found the same spatial route in all first-round cells. |
| The failed Salinas v1 attempt is an EGAB efficacy result. | unsupported; infrastructure failure | A complete comparable framework block would be required. | The shared remote user-site NumPy package became transiently incomplete after one completed round. v1 stopped without retry and is retained only as failure evidence. |
| The current sampled-state result establishes general effectiveness or general multi-round research efficiency. | planned | Independent prospectively selected task blocks with Native and Uniform controls and more task-level replication. | Current evidence supports the first-hypothesis startup mechanism across three hidden families and a bounded selected-task multi-round advantage over Uniform; stable superiority over Native and population-level generality remain unconfirmed. |
| GNW method-case or pooled sign-test p-values establish independent population-level significance. | unsupported | More independent benchmark instances and non-reused methods/comparators would be required. | Sign tests and bootstrap intervals are descriptive supplements because methods, comparators, and hidden cases are dependent. |
| `VERIFIED_POLICY_BRIEF` is always better than `FREE_TEXT_BRIEF`. | unsupported | Would require consistent matched evidence. | Structured policy is a tested treatment; if results are mixed, report the boundary. |
| Proxy/model-assisted memo review is independent human validation. | unsupported | Independent human reviewer edits or scores would be required. | Call it proxy review or model-assisted review unless independent humans are involved. |
| Artifact contract reduces prompt-length, retrieval-only, and leakage confounds. | supported as design | `artifact-contract`, curation rules, diagnostic arms. | The protocol separates no-brief, free-text, verified-policy, search-only, and irrelevant-brief exposure. |
| Censored and failed runs are retained for audit. | supported as protocol | Valid-run curation and target metrics outputs. | Excluded and censored runs are listed with explicit reasons instead of being deleted. |
| GPU run count, launch order, and stop rules are predeclared before treatment aggregation. | supported as protocol | GPU run budget sheet and run manifests. | Run blocks and stop rules are fixed before treatment results are interpreted. |
| Mixed or failed outcomes are interpreted with predeclared writing rules. | supported as protocol | Failure-result writing templates and claim ledger status. | Weak, mixed, proxy-only, unavailable, or contaminated results are reported as boundaries rather than hidden positives. |

## Required Evidence Before Upgrading Planned Claims

| Claim to upgrade | Minimum requirement |
|---|---|
| Direct Agent Failure Attribution result | Direct package or justified equivalent installed; 3 arms x at least 3 matched repeats; target-lock and curation complete. |
| Direct LLM Inference Acceleration result | Direct or explicitly justified acceleration proxy asset; same three-arm matched protocol. |
| Direct AI Text Detection result | Direct or explicitly justified detector-design proxy asset; same three-arm matched protocol. |
| Structured policy beats prose | Matched `VERIFIED_POLICY_BRIEF` vs `FREE_TEXT_BRIEF` target metrics and endpoint/process evidence. |
| Retrieval-only is insufficient | `SEARCH_ONLY` diagnostic arm compared against `VERIFIED_POLICY_BRIEF` under shared evidence fingerprint. |
| General sampled-state EGAB effectiveness | Additional independent task-level replication sufficient to estimate heterogeneity; do not pool unlike benchmark metrics. |
| Multi-round research-search efficiency | One compact prospectively frozen fast task with matched Native, Uniform, and Literature arms, equal budgets, and trajectory metrics. |

## Writing Rule

Every empirical sentence in the paper should be traceable to one of:

- a supported result table;
- a planned-results placeholder;
- a proxy-only row with explicit label;
- a protocol or method artifact.

If a sentence cannot be traced to one of those surfaces, remove it or move it to future work.
