# Paper Story Lock

This note locks the paper story before GPU-heavy experiments. It should guide edits to the abstract, introduction, contribution list, experiment captions, and reviewer response.

## One-Sentence Thesis

EGAB makes the pre-run human/literature insight prior in autonomous research-agent search explicit, auditable, and experimentally comparable.

## Stable Research Question

If a DeepScientist-style autonomous research agent is a budget-limited sequential search process, can a pre-execution insight prior be constructed, mounted, isolated from controls, and tested for warm-start efficiency under matched task, budget, evaluator, and downstream-agent conditions?

## Problem

Autonomous AI-scientist systems increasingly automate hypothesis generation, code or experiment execution, analysis, and iteration. These systems often use literature, memory, task context, human goals, or generated ideas, but the starting prior is usually entangled with the rest of the platform.

Because of that entanglement, an endpoint improvement is hard to attribute. It may come from retrieval, prompt length, better tools, different agent logic, hidden feedback, post-run memory, or the actual pre-run prior.

## Method

EGAB is a pre-execution prior-construction layer. It reads task context and retained evidence, builds a reviewable memo, and compiles the reviewed memo into two agent-facing artifacts:

- `agent_brief.md`: a compact operational brief for the downstream agent.
- `policy_ir.json`: a structured, machine-checkable record of routes, evidence IDs, risks, pivot rules, avoid lists, abstention states, and claim boundaries.

The downstream agent, benchmark package, evaluator, model/backend, budget, and allowed edit surface remain fixed. EGAB manipulates only the information visible before the first autonomous action.

## Evaluation Logic

The primary evaluation is warm-start efficiency, not universal final-score superiority.

Each task first uses `NO_BRIEF` cold-start calibration to define a fixed `baseline@K` or benchmark-defined target. EGAB arms are then compared on whether they reach the same target in fewer rounds, less wall-clock time, or lower cost.

Primary metrics:

- `rounds_to_target`
- `cost_to_target`
- `time_to_valid_submission`
- `AUC_over_budget`

Mechanism metrics:

- brief-read rate
- evidence-use rate
- route-adoption rate
- invalid-proposal rate
- evaluator-pass rate
- contamination check

Endpoint metrics remain secondary and benchmark-native.

## DeepScientist Task Identity

Paper-facing task names are:

- Agent Failure Attribution
- LLM Inference Acceleration
- AI Text Detection

Labels such as `B4`, `B6`, `B8`, `T1`, and `T3` are internal catalog IDs, asset IDs, or public-main proxy tracks. They must not appear as the main task names in paper tables or claims.

Direct DeepScientist claims require the corresponding task-family package or official evaluator. If only a public-main proxy is runnable, the paper must label the result as proxy evidence.

## Contributions

The paper should make four bounded contributions.

1. It identifies the pre-run insight prior as an under-studied variable in autonomous research-agent search.
2. It introduces EGAB, an evidence-to-policy compiler that turns reviewed human/literature insight into auditable agent artifacts.
3. It defines an artifact-isolated ablation protocol separating no brief, retrieval-only context, prose briefing, structured policy briefing, and irrelevant briefing.
4. It provides a warm-start evaluation package with mechanism metrics, endpoint metrics, valid-run curation, and clear direct/proxy claim boundaries.

Contribution 4 should be strengthened to empirical endpoint claims only after matched GPU runs complete.

## Supported Claims

- EGAB is a prior-construction and audit layer, not a full AI scientist.
- EGAB can be mounted before DeepScientist-style systems without changing the downstream agent.
- EGAB enables controlled prior ablations under matched task, seed, budget, evaluator, and artifact conditions.
- Warm-start efficiency is the right primary claim when endpoint outcomes are noisy or heterogeneous.
- Negative or mixed endpoint results can still define the boundary of where a prior helps.

## Claims To Avoid

- EGAB universally improves final endpoint scores.
- Structured policy is always better than free-text briefing.
- Retrieval-only baselines are irrelevant.
- Public-main proxy tracks are direct DeepScientist paper-task results.
- Public-dev scores are official hidden leaderboard scores.
- Proxy review equals independent human validation.
- Treatment artifacts can use baseline trajectories or post-run debug logs.

## Introduction Beats

Use this order in the introduction:

1. AI-scientist systems are closed-loop research search systems.
2. Expensive sequential search depends strongly on the starting prior.
3. Current systems entangle literature, memory, human input, tools, and agent design.
4. Therefore the pre-run human/literature insight prior is not isolated as a controlled variable.
5. EGAB operationalizes that prior as auditable artifacts.
6. Artifact isolation enables matched ablations.
7. The main empirical question is warm-start efficiency under equal budgets.
8. Direct/proxy boundaries are explicit, especially for DeepScientist task-family validation.

## Abstract Guardrails

The abstract should:

- define insight prior;
- say EGAB is pre-execution and non-invasive;
- name `agent_brief.md` and `policy_ir.json`;
- describe the ablation arms;
- name warm-start metrics;
- name the three DeepScientist task families;
- state that endpoint gains are task-dependent.

The abstract should not:

- imply EGAB has already completed all direct DeepScientist task-family runs if only proxy assets are available;
- imply final-score dominance;
- imply hidden replay or official leaderboard validation without evidence.

## Paper Verdict Template

Use this conservative verdict until all GPU runs are complete:

> EGAB operationalizes human/literature insight as an auditable pre-run prior for autonomous research agents. The current evidence and planned DeepScientist task-family validation support evaluating EGAB primarily through warm-start efficiency, artifact compliance, and process-control metrics, with endpoint gains treated as task-dependent outcomes.
