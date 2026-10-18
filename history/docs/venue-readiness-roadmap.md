# Venue-Readiness Roadmap

This document turns the current advisor-style review into an executable roadmap for making EGAB defensible as an NLP/agent paper.

## 1. Core Positioning

EGAB should be positioned as an **insight-prior and evidence-to-policy compiler for autonomous research agents**.

The paper should start from the following research gap: AI-scientist systems increasingly automate research loops, but their initial research prior is rarely isolated as an experimental factor. Existing systems may use literature, memory, feedback, or human goals, yet these signals are usually embedded inside a full agent architecture.

The central claim is therefore not that EGAB retrieves more papers or writes a better prompt. The central claim is:

> EGAB converts task context, researcher insight, literature priors, retrieved evidence, and review actions into a machine-checkable route policy that can initialize, constrain, and audit downstream research-agent search.

This positioning separates EGAB from survey-generation systems, paper summarizers, ordinary long-context prompting, and full AI-scientist systems. EGAB is not the autonomous scientist itself; it studies the missing pre-run channel that gives such a scientist a controlled starting prior.

## 2. Contribution Boundary

The paper should emphasize four contributions:

1. **Controlled insight-prior interface**: researcher insight and systematic literature priors are isolated as a pre-run variable for autonomous research agents.
2. **Evidence-to-policy compilation**: heterogeneous insight, evidence, and review actions are compiled into `policy_ir.json`.
3. **Verified agent briefing**: `agent_brief.md` is derived from the reviewed memo and checked for consistency with the policy IR.
4. **Mechanism-level route audit**: downstream behavior is evaluated through route adoption, invalid proposals, repeated failures, pivot latency, time-to-best, and endpoint metrics.

The Bayesian-optimization analogy should be used as motivation rather than as an algorithmic claim. The defensible statement is: when sequential evaluations are expensive, a better starting prior can improve early sample efficiency; EGAB tests whether an analogous effect appears in textual autonomous research-agent trajectories.

The paper should de-emphasize tool integration details such as MinerU, Docling, MCP servers, STORM, Beaver, or GeAR. These can appear as optional retrieval infrastructure, not as the main contribution.

## 3. Required Main Experiment

The strongest next experiment is the three-arm structure test:

| Arm | Input to downstream agent | Purpose |
|---|---|---|
| `NO_BRIEF` | no EGAB artifact | baseline agent search |
| `FREE_TEXT_BRIEF` | prose evidence summary with similar evidence content | controls for giving the agent more background text |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` backed by verified `policy_ir.json` | tests whether structured policy adds value beyond prose |

All arms must match:

- task and evaluator;
- downstream agent;
- model/backend;
- seed set;
- budget;
- launcher;
- data split;
- allowed edit surface.

## 4. Primary Metrics

Endpoint score alone is not enough. The primary evidence should be mechanism-level:

| Metric | Why it matters |
|---|---|
| frontier adoption rate | whether the agent follows evidence-backed route priorities |
| invalid proposal rate | whether policy constraints reduce infeasible edits |
| repeated failed-route rate | whether pivot rules reduce wasted search |
| pivot latency | how quickly the agent moves away from failing routes |
| time-to-best | whether better priors improve early search |
| AUC-over-rounds | whether early advantages persist across budget horizons |
| best@10/20/50/100 | comparable endpoint summary by budget horizon |

The paper can claim endpoint improvement only when endpoint metrics improve under matched seeds and equal budgets. If endpoint scores are mixed but process metrics improve, the claim should remain workflow-control and auditability.

## 5. Minimum Evidence Package

Before writing a venue-facing paper, EGAB should have:

- at least one full three-arm experiment with matched seeds and equal budgets;
- one non-LM or non-nanoGPT task showing task-adaptive route taxonomy;
- `policy_ir.json` validation for all verified-policy runs;
- route trajectory logs sufficient to compute process metrics;
- valid-run curation with explicit exclusion reasons;
- a table separating endpoint metrics from process metrics;
- a limitation statement that proxy review is not independent human validation.

## 6. Reviewer-Risk Controls

Expected reviewer concerns and required responses:

| Reviewer concern | Required control |
|---|---|
| "This is just prompt engineering." | show verified `policy_ir.json`, schema checks, and policy/brief consistency verification |
| "More text explains the gain." | include `FREE_TEXT_BRIEF` with comparable evidence content |
| "This is just another AI Scientist." | state that EGAB fixes the downstream agent and studies the pre-run prior interface rather than replacing the full research loop |
| "Endpoint gains are stochastic." | report matched seeds, AUC-over-rounds, time-to-best, and process metrics |
| "Human-in-the-loop is overstated." | call model review `proxy review`; reserve human claim for real human edits/scores |
| "Route taxonomy is benchmark-specific." | show dynamic route-family scoring or a second task family |
| "Retrieval quality is unclear." | report retained/rejected evidence and retrieval-quality gates |

## 7. Go / No-Go Criteria

Proceed to paper drafting if:

- `VERIFIED_POLICY_BRIEF` improves at least two process metrics over `FREE_TEXT_BRIEF`;
- endpoint metrics are non-negative or explainably mixed;
- all comparisons use matched seeds and equal budgets;
- route-audit logs show the downstream agent actually used or responded to the brief.

Downgrade claims if:

- endpoint improves but process metrics do not;
- `FREE_TEXT_BRIEF` matches or beats verified policy;
- the downstream agent ignores the mounted brief;
- retrieval evidence is generic or poorly matched.

Do not claim:

- universal endpoint improvement;
- independent human validation from proxy review;
- causal benefit from retrieval alone;
- superiority from unmatched or exploratory comparisons.

## 8. Immediate Next Work

For a complete external benchmark selection matrix and two-day execution plan, see `docs/research-agent-benchmark-plan.md`.

1. Freeze one `experiment_protocol.json` for the three-arm structure test.
2. Generate matched `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` artifacts from the same retained evidence.
3. Generate arm-level process tables with `scripts/aggregate_process_metrics.py` from `route_trajectory_summary.json`.
4. Generate valid-run endpoint tables with `scripts/aggregate_endpoint_metrics.py` from `main_valid_runs.csv`.
5. Generate paired treatment-control deltas with `scripts/compare_matched_arms.py` for matched seeds.
6. Package the artifact chain with `scripts/generate_experiment_report.py`.
7. Run a small matched-seed pilot before spending large GPU/API budget.
8. Promote only the metrics that pass the pre-registered go/no-go criteria.
