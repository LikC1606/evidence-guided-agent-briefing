# Paper Story Lock

This note locks the paper story before GPU-heavy experiments. It should guide edits to the abstract, introduction, contribution list, experiment captions, and reviewer response.

## One-Sentence Thesis

EGAB turns first-task scholarly and implementation sources into a frozen reliability-weighted generalized Bayesian prior whose finite-budget value can be measured beyond identical evidence and an identical route menu.

## Stable Research Question

For a first-time task, does a source-reliability-weighted prior over research routes improve DeepScientist or AutoResearch early search beyond identical evidence and a uniform prior over the same routes?

## Problem

Autonomous AI-scientist systems increasingly automate hypothesis generation, code or experiment execution, analysis, and iteration. These systems often use literature, memory, task context, human goals, or generated ideas, but the starting prior is usually entangled with the rest of the platform.

Because of that entanglement, an endpoint improvement is hard to attribute. It may come from retrieval, prompt length, better tools, different agent logic, hidden feedback, post-run memory, or the actual pre-run prior.

## Method

EGAB is a pre-execution task-local evidence and prior layer. It searches for and downloads relevant papers, repositories, and documentation, audits exact source provenance, and uses an independent local Codex Prior Compiler to produce:

- `evidence.json` plus `sources/`: the frozen evidence snapshot shared by both evidence-bearing arms.
- `prior.md` plus `prior.json`: advisory routes and a frozen v2 categorical prior computed from task relevance, source reliability, applicability, and directional support.

The downstream agent, benchmark package, evaluator, model/backend, budget, allowed edit surface, and starting code/data state remain fixed. The prior is frozen once before the first autonomous action and cannot ingest current-run endpoints. It advises rather than enforces: no automatic repair, retry, route blocking, or per-round EGAB update is part of the intervention.

V1 Bayesian, soft-prior, and V1-V4 verified-policy experiments remain compatibility or historical evidence. They must not be relabeled as v2 confirmatory evidence.

## Evaluation Logic

The four confirmatory arms are `NO_PRIOR`, `EVIDENCE_ONLY`, `UNIFORM_PRIOR`, and `EGAB_PRIOR`. The required primary comparisons are `EGAB_PRIOR - EVIDENCE_ONLY` and `EGAB_PRIOR - UNIFORM_PRIOR`. Diagnostic-only `PERMUTED_PRIOR` preserves the probability multiset while breaking route matching. It is excluded from primary block completeness and multiple-testing correction.

Equal-budget route probes estimate bounded route outcomes `r` after all prior hashes are frozen. The theory diagnostic is `alignment = sum_z (q_z - u_z) r_z`; probe outputs never enter prior construction or counted-agent prompts. Warm-start efficiency is primary, while benchmark-native endpoints remain required.

Primary metrics:

- `rounds_to_target`
- `cost_to_target`
- `time_to_valid_submission`
- `AUC_over_budget`
- benchmark-native final endpoint

Mechanism metrics:

- prior-read rate
- evidence-access rate
- initial-route adoption and modification rates
- route deviation and route switches after feedback
- invalid-experiment rate
- contamination and evidence-snapshot checks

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
2. It introduces a reproducible first-task acquisition and provenance pipeline plus an independent advisory Prior Compiler.
3. It defines artifact-isolated evidence-only, uniform, informative, and permuted controls that separate retrieval, route-menu, and route-matching effects.
4. It links frozen prior alignment to predicted and observed early-search effects through treatment-blind route probes.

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
- name `evidence.json`, `prior.md`, and the frozen source package;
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

> EGAB operationalizes first-task literature and implementation evidence as a frozen reliability-weighted generalized Bayesian prior for autonomous research agents. Its primary tests compare informative mass against identical evidence and a uniform prior over identical routes; route probes test whether prior alignment predicts early-search lift, while endpoint gains remain task-dependent and require matched completed runs.
