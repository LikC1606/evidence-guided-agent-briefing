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

## Writing Rule

Every empirical sentence in the paper should be traceable to one of:

- a supported result table;
- a planned-results placeholder;
- a proxy-only row with explicit label;
- a protocol or method artifact.

If a sentence cannot be traced to one of those surfaces, remove it or move it to future work.
