# Evidence-Guided Agent Briefing: Human Insight Priors for AI-Scientist Search

## Abstract

Autonomous AI-scientist systems increasingly automate research loops that include idea generation, experiment design, code execution, result analysis, and iterative refinement. These systems are naturally budgeted sequential search procedures: early choices determine which parts of the research space are explored before compute, API, or time budgets are exhausted. Human researchers, however, rarely begin such search from an empty state. They use literature-derived priors, domain intuition, and failure knowledge to select promising starting directions. This paper studies how such human/literature insight can be converted into an auditable pre-run prior for autonomous research agents. We introduce Evidence-Guided Agent Briefing (EGAB), a pre-execution layer that converts task context and retrieved evidence into a human-readable memo, supports revision, and compiles the result into an agent-readable brief or policy artifact. EGAB is not itself a full AI scientist; it is a controlled interface for initializing one. The central evaluation question is whether different prior conditions—no brief, retrieval-only, free-text brief, structured policy brief, and irrelevant brief—change early search behavior, route adoption, failure rates, budget efficiency, and benchmark-native endpoint trends under matched downstream agents and budgets.

## 1. Introduction

AI-scientist systems aim to automate the full research loop: generating hypotheses, designing experiments, writing and executing code, analyzing observations, and iterating on new directions. Recent systems differ in architecture, but they share a common operational structure. They perform budgeted sequential search over research actions, where each experiment consumes scarce resources and the resulting observations influence the next candidate route. Under such budgets, the initial state of the search matters.

Human scientific work rarely begins from an unconstrained cold start. A researcher usually brings an insight: a conjecture formed from domain expertise, a synthesis of prior literature, or a belief about which mechanisms are likely to be productive. In sequential optimization, prior information and warm starts are known to affect sample efficiency when evaluations are expensive. We use this as a conceptual lens rather than a literal claim that existing AI-scientist systems implement Bayesian optimization. If autonomous research agents behave as sequential search systems, then the quality and structure of their starting prior should be a measurable part of the workflow.

Current AI-scientist systems often use literature, task context, feedback, memory, or human goals, but these sources are typically embedded inside a larger platform. As a result, it is difficult to answer a narrower causal question: what happens if the downstream agent, task, budget, and evaluation are fixed, but the pre-run human/literature insight prior is changed? Without this isolation, improvements may come from the agent architecture, retrieval volume, prompt length, tool access, or evaluator differences rather than from the insight prior itself.

We introduce Evidence-Guided Agent Briefing (EGAB), a pre-execution briefing layer for autonomous research agents. EGAB converts task context and retrieved evidence into a human-readable memo, allows human or proxy revision, and compiles the revised memo into an agent-readable brief or policy. The downstream agent remains autonomous: EGAB supplies direction, evidence boundaries, risk controls, and pivot rules, but it does not hard-code a fixed solution path or use hidden endpoint outcomes to construct the treatment. This design allows the prior itself to be manipulated and audited.

The main contribution is therefore not another literature-search system or another full AI scientist. EGAB studies a missing interface in AI-scientist workflows: human/literature insight as a controlled, auditable pre-run prior. The evaluation should compare no-brief, retrieval-only, free-text brief, structured policy brief, and irrelevant-brief conditions under matched downstream agents, seeds, budgets, and benchmark-native metrics. The key evidence should include both process metrics—whether the agent reads the brief, follows or rejects recommended routes, avoids invalid actions, and reaches valid attempts quickly—and endpoint metrics such as best-so-far score or area under the budget curve.

## 2. Related Work

### 2.1 AI-scientist systems

Recent AI-scientist systems automate increasingly large portions of the research loop. The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, and AutoResearchClaw automate idea generation, experiment execution, analysis, writing, review, or iterative improvement. These systems differ architecturally, but they share a common pattern: research is treated as a budgeted sequential search over candidate directions, with new experimental feedback used to decide what to try next. Human-in-the-loop systems such as Agent Laboratory, Virtual Lab, and Claw AI Lab further show that human goals and feedback can be valuable in agentic research workflows. However, these works generally embed human input inside a complete platform. They do not isolate the pre-run human or literature insight itself as a controlled variable while holding the downstream agent, task, budget, and evaluation fixed.

### 2.2 Scientific co-scientists and executable benchmarks

Scientific co-scientist systems such as AI co-scientist, Coscientist, ChemCrow, BioDiscoveryAgent, SciAgents, and Robin demonstrate that literature retrieval, tool use, debate, and domain-specific execution can support hypothesis generation and scientific workflow automation. In parallel, benchmarks such as ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, CORE-Bench, and DiscoveryWorld move evaluation toward executable and verifiable research tasks. These benchmarks are important for EGAB because they make process traces, failure modes, and benchmark-native endpoint scores observable. Yet they are evaluation environments, not methods for constructing or comparing human/literature priors before agent execution.

### 2.3 Ideation, literature synthesis, and optimization priors

ResearchAgent, Scideator, IdeaSynth, IRIS, and AI Idea Bench study literature-grounded research ideation and human-AI idea refinement. STORM and AutoSurvey-style systems retrieve and synthesize literature into structured reports. These systems are close to EGAB's evidence-construction stage, but their typical output is a human-facing idea or survey rather than an auditable agent-readable prior tested in downstream autonomous experimentation. Separately, warm-start Bayesian optimization, meta-learned hyperparameter optimization, and expert-prior BO show that prior information can improve sample efficiency when evaluations are expensive. EGAB transfers this prior-quality question to textual AI-scientist search trajectories.

### 2.4 Comparison summary

| Line of work | Representative works | Role of automation | How prior knowledge enters | Controlled study of human/literature insight as a pre-run prior? | EGAB distinction |
|---|---|---|---|---:|---|
| Full-loop AI scientists | The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, AutoResearchClaw | Generate ideas, run experiments, write reports, review outputs, and iterate | Agent-generated ideas, task templates, search trees, findings memory, or retrieved context | No | EGAB does not replace the AI scientist; it controls the starting prior given to one before search begins. |
| HITL research labs | Agent Laboratory, Virtual Lab, Claw AI Lab | Combine human goals or feedback with agent literature review, experimentation, and reporting | Human ideas, feedback checkpoints, dashboards, artifact inspection | Partial | EGAB isolates the memo-to-brief/policy channel itself instead of evaluating an entire lab platform. |
| Scientific co-scientists | AI co-scientist, Coscientist, ChemCrow, BioDiscoveryAgent, SciAgents, Robin | Generate hypotheses or execute domain workflows with scientific tools and agents | Literature retrieval, debate, domain tools, lab feedback, archive search | No | EGAB is domain-general and evaluates whether insight priors alter downstream agent behavior under matched budgets. |
| ML/code research agents | MLR-Copilot, AIDE, AlphaEvolve, DeepEvolve, CodeEvolve | Search over code, algorithms, or ML experiments with executable evaluators | Retrieved code, evaluator feedback, internal memory, evolutionary search | No | EGAB supplies an auditable pre-run prior that can initialize these search loops. |
| Scientific-agent benchmarks | ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, CORE-Bench, DiscoveryWorld | Evaluate agents on scientific discovery, ML engineering, reproducibility, or research-engineering tasks | Benchmark statement, files, scoring rubrics, tools | No | EGAB uses such environments to test process metrics and endpoint trends under matched prior conditions. |
| Human-AI ideation | ResearchAgent, Scideator, IdeaSynth, IRIS, AI Idea Bench | Help generate or refine research ideas | Literature-grounded facets, novelty checks, human feedback, MCTS expansion | Mostly no downstream execution | EGAB connects ideation output to autonomous experimentation and measures route adoption and budget efficiency. |
| Literature synthesis systems | STORM, AutoSurvey, AutoSurvey2, Agentic AutoSurvey | Retrieve, organize, and synthesize literature into reports | Web/paper retrieval, outline generation, citation organization, multi-stage synthesis | No | EGAB converts synthesis into agent-readable research-search priors rather than only human-facing surveys. |
| Prior-aware optimization | Warm-start BO, meta-learned HPO, expert-prior BO | Improve sample efficiency in expensive sequential optimization | Previous tasks, meta-learned priors, expert beliefs, prior means/distributions | Yes, but in formal BO/HPO | EGAB transfers the prior-quality question to textual AI-scientist search trajectories. |

## 3. Method

EGAB is a pre-execution prior-construction layer for autonomous research agents. Given a research task, it retrieves and organizes relevant evidence, produces a human-readable memo, incorporates revision, and compiles the result into downstream agent artifacts. The downstream agent is still responsible for proposing and executing research actions. EGAB only initializes that search with an auditable prior.

### 3.1 Problem formulation

Let `T` denote the task context: objective, benchmark, metric, allowed edit surface, forbidden actions, budget, resource limits, and success rule. Let `E` denote the retained evidence pool from scholarly papers, documentation, GitHub repositories, local project artifacts, and task-visible public data diagnostics. Let `M` denote a reviewed memo that synthesizes task context and evidence into route candidates, failure modes, metric constraints, and claim boundaries. Given `T`, `E`, and `M`, EGAB produces an agent-facing brief `A`, an optional machine-readable policy `P`, and isolated arm artifacts `I`.

The target property is not to prove that a route will improve endpoint score. The target property is that the starting prior supplied to the downstream agent is inspectable, evidence-linked, and comparable across ablation arms.

### 3.2 Pipeline

The intended dataflow is:

```text
task context
+ retrieved evidence
+ researcher or proxy revision
→ reviewed memo
→ agent-readable brief / policy
→ autonomous downstream research search
```

EGAB implements this dataflow through five stages.

1. **Project and task grounding.** EGAB first reads local project context and task-visible files to identify the benchmark contract, evaluation metric, data constraints, allowed edits, forbidden edits, available budget, baseline regime, and resource limits. This step prevents retrieval from being driven only by generic keywords.
2. **Context-driven evidence acquisition.** EGAB formulates targeted questions from the grounded task context, then searches scholarly sources, documentation, GitHub projects, and local artifacts. Retained evidence is normalized into evidence cards with stable identifiers, source type, task-linked summaries, and relevance labels such as support, contradiction, limitation, or implementation relevance.
3. **Memo construction and review.** EGAB synthesizes retained evidence and project constraints into a human-readable memo. The memo records route candidates, route-fit analysis, failure-mode evidence, baseline or metric evidence, claim-boundary evidence, and open risks. A human reviewer or proxy reviewer may promote, demote, constrain, or reject memo recommendations. If a model performs this step, it should be described as proxy review, not independent human validation.
4. **Policy and brief compilation.** EGAB compiles the reviewed memo into an agent-facing brief and, when the structured arm is used, a machine-readable `policy_ir.json`. The brief is compact execution guidance for the downstream agent. The policy exposes route clusters, evidence links, review actions, pivot rules, avoid lists, abstention state, known failure modes, and claim boundaries.
5. **Verification and arm isolation.** EGAB verifies schema validity, evidence references, artifact manifests, expected hashes, claim boundaries, and no-brief isolation before downstream execution. After execution, EGAB can audit route trajectories and curate valid runs, but post-run endpoint outcomes must not be fed back into treatment artifacts for the same ablation.

### 3.3 Artifact surfaces

The design separates four surfaces that are often conflated in prompt-based systems.

| Surface | Representative artifact | Reader | Purpose | Paper-facing discipline |
|---|---|---|---|---|
| Evidence surface | `evidence_registry.json`, retrieval summaries, source notes | Method auditor | Record what information was retained and why it is task-relevant. | Evidence supports route consideration, not endpoint proof by default. |
| Review surface | `memo_for_review.md`, `reviewed_memo_v2.md` | Human or proxy reviewer | Allow route recommendations, risks, and weak evidence to be corrected before downstream use. | Proxy review must not be reported as independent human validation. |
| Policy surface | `policy_ir.json` | Verifier and analysis scripts | Make route priors, evidence IDs, pivot rules, avoid rules, abstention, and claim boundaries machine-checkable. | Policy confidence is not benchmark score. |
| Agent surface | `agent_brief.md`, optional legacy `agent_context.md` | Downstream research agent | Provide compact operational guidance before free optimization. | The brief supplies priors and constraints but must not hard-code hidden endpoint-derived solutions. |

### 3.4 Policy IR

The structured arm uses `policy_ir.json` as the authoritative audit object for the compiled route policy. Its fields include the contract version, source, task, task context, evidence cards, route clusters, route taxonomy, review actions, pivot rules, avoid list, known failure modes, claim boundaries, abstention decision, and generated artifact pointers.

Route clusters are policy-level route priors. Each non-abstaining route should link to supporting evidence IDs and should state the route family, priority, and task fit. Pivot rules specify when the downstream agent should move away from a route, while avoid lists encode evaluator, data, seed, budget, or allowed-edit constraints. Abstention is valid when evidence is too thin, contradictory, unrelated to the benchmark, or incompatible with task constraints.

The verifier checks that required fields exist, evidence IDs are referenced correctly, route taxonomy is compatible with the task context, claim boundaries are present, arm manifests are consistent, and no-brief isolation is preserved. The verifier does not prove evidence truth, route optimality, endpoint superiority, or absence of all hidden contamination outside the recorded artifact contract.

### 3.5 Ablation artifact contract

EGAB's evaluation relies on arm-specific artifact isolation. Each arm must expose only the artifacts allowed by its contract.

| Arm | Mounted artifacts | Purpose | Required invariant |
|---|---|---|---|
| `NO_BRIEF` | Empty declaration only | Cold-start baseline. | No memo, evidence registry, brief, policy, or EGAB arm artifact may be exposed. |
| `SEARCH_ONLY` | Search results or evidence summaries without reviewed memo or compiled policy | Isolate retrieval value. | No reviewed memo or `policy_ir.json`; evidence should be task-relevant and leakage-safe. |
| `FREE_TEXT_BRIEF` | Prose brief derived from the same retained evidence | Control for information content without verified policy structure. | Must not mount `policy_ir.json`; should share evidence fingerprint with the structured arm. |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` and `policy_ir.json` | Test whether structured policy improves controllability and auditability beyond prose evidence. | Must pass schema, evidence-link, claim-boundary, manifest, and hash checks. |
| `IRRELEVANT_BRIEF` | Plausible but task-irrelevant brief | Negative control for generic extra context. | Should not contain task-specific evidence or hidden benchmark information. |

This contract is central to the causal interpretation. If the free-text and structured arms use different evidence pools, the comparison confounds evidence amount with policy structure. If the control arm sees treatment artifacts, the comparison is contaminated. If post-run endpoint outcomes are used to regenerate the treatment brief, the result is post-hoc and cannot support a clean prior-effect claim.

## 4. Evaluation Plan

The evaluation should treat prior quality as the manipulated variable. The downstream agent, benchmark task, budget, seed, and scoring metric should be held fixed wherever possible.

| Arm | Interpretation |
|---|---|
| `NO_BRIEF` | Cold-start autonomous search with no EGAB artifact exposure. |
| `SEARCH_ONLY` | Retrieved evidence is available, but no reviewed memo or compiled policy is supplied. |
| `FREE_TEXT_BRIEF` | Human/literature insight is supplied as unstructured prose. |
| `VERIFIED_POLICY_BRIEF` | Human/literature insight is compiled into structured agent-readable policy. |
| `IRRELEVANT_BRIEF` | Negative control for generic extra context. |

Primary process metrics should include brief-read rate, policy-read rate, route adoption, invalid-action or crash rate, time-to-first-valid-attempt, and contamination checks. Endpoint metrics should use benchmark-native scores and budgeted summaries such as best-so-far at checkpoints and area under the budget curve. Endpoint gains should be interpreted only when process metrics show that the prior was actually read and plausibly affected the search.

### 4.1 Mechanism metrics

Process metrics are primary because EGAB is designed to change how the downstream agent searches. The most direct metrics are:

| Metric | Definition | Expected signal if EGAB works |
|---|---|---|
| Brief-read rate | Fraction of runs where the downstream agent reads the mounted brief before substantive task actions. | Higher for non-empty EGAB arms; required for mechanism interpretation. |
| Policy-read rate | Fraction of structured-arm runs where `policy_ir.json` is read or otherwise available to the downstream agent. | Higher for `VERIFIED_POLICY_BRIEF`; zero for arms without policy. |
| Route adoption rate | Fraction of proposals aligned with policy route clusters. | Higher when the structured prior changes early search. |
| Invalid proposal rate | Fraction of proposals violating evaluator, data, budget, seed, or allowed-edit constraints. | Lower when avoid lists and task contracts are effective. |
| Repeat failure rate | Fraction of repeated route attempts after a known failed route family. | Lower when pivot rules are effective. |
| Time-to-valid-candidate | Number of rounds until the first valid candidate under the benchmark contract. | Lower when the prior removes wasted early exploration. |
| Artifact contamination rate | Fraction of runs exposing artifacts forbidden by their arm. | Should be zero after curation. |

### 4.2 Endpoint metrics

Endpoint metrics should be benchmark-native and reported only after valid-run curation. Useful budgeted summaries include final score, best score at fixed checkpoints, area under the best-so-far curve, time-to-threshold, and cost-to-best. For small seed counts, the paper should report paired deltas, win/tie/loss counts, and confidence or bootstrap intervals where possible, but avoid strong significance language.

Endpoint results should be interpreted with mechanism evidence. If endpoint improves but route metrics do not change, the result is a task-specific endpoint observation without strong support for the EGAB mechanism. If route metrics improve but endpoint ties, the result still supports workflow-control and auditability claims, but not endpoint superiority. If both process and endpoint metrics improve under matched seeds and equal budgets, the result supports a task-specific efficiency claim.

### 4.3 Valid-run curation

Before aggregation, runs should satisfy pre-declared inclusion criteria: complete status, matched seeds, equal budget, same downstream agent and model/backend, same benchmark and evaluator, same allowed edit surface, clean artifact manifests, and no treatment artifact exposure in the control arm. Exclusion criteria should remove debug, smoke, stale, partial, API-failed, contaminated, or unmatched runs. This curation is necessary because a small number of contaminated or partial agent runs can dominate endpoint summaries.

## 5. Experiments

This section summarizes the current paper-facing evidence. The experiment evidence audit is recorded in `docs/experiment-evidence-audit.md`. We separate main evidence, supporting evidence, component evidence, and negative evidence to avoid overclaiming.

### 5.1 Main controlled three-arm experiment: nanoGPT routefix v3

The main controlled experiment evaluates EGAB on an AutoResearch nanoGPT free-route optimization task. The downstream agent optimizes validation bits-per-byte (`val_bpb`; lower is better). The protocol uses six matched seeds, a shared canonical baseline per seed, and five candidate rounds per arm. The three arms are `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF_ROUTEFIX_V3`.

| Arm | n | best@5 mean ↓ | best@5 median ↓ | AUC-best@5 mean ↓ | AUC-best@5 median ↓ | crash mean ↓ |
|---|---:|---:|---:|---:|---:|---:|
| `NO_BRIEF` | 6 | 4.120341 | 4.124578 | 4.212835 | 4.218814 | 0.333333 |
| `FREE_TEXT_BRIEF` | 6 | 4.059050 | 4.062086 | 4.166783 | 4.149195 | 0.000000 |
| `VERIFIED_POLICY_BRIEF_ROUTEFIX_V3` | 6 | 4.028895 | 4.065529 | 4.110701 | 4.130338 | 0.000000 |

`VERIFIED_POLICY_BRIEF_ROUTEFIX_V3` has the best mean best@5 and the best mean AUC-best@5. Paired comparisons show that the verified policy arm wins best@5 in 4/6 seeds against `NO_BRIEF` and 3/6 seeds against `FREE_TEXT_BRIEF`. It wins AUC-best@5 in 4/6 seeds against `NO_BRIEF` and 5/6 seeds against `FREE_TEXT_BRIEF`.

| Comparison | Metric | Mean delta | Bootstrap 95% CI | Wins |
|---|---|---:|---:|---:|
| V3 vs `NO_BRIEF` | best@5 | 0.091445 | [-0.036779, 0.261837] | 4/6 |
| V3 vs `NO_BRIEF` | AUC-best@5 | 0.102135 | [0.011713, 0.203977] | 4/6 |
| V3 vs `FREE_TEXT_BRIEF` | best@5 | 0.030155 | [-0.070585, 0.137524] | 3/6 |
| V3 vs `FREE_TEXT_BRIEF` | AUC-best@5 | 0.056083 | [-0.094527, 0.201622] | 5/6 |

The strongest interpretation is a search-efficiency result. The verified policy arm improves mean early-budget performance and AUC-best@5, especially relative to no brief. However, endpoint effects are heterogeneous: `FREE_TEXT_BRIEF` has a slightly better median best@5 than V3, so the result should not be described as decisive final-endpoint dominance.

### 5.2 Longer-horizon nanoGPT support

A separate 100-round nanoGPT table provides longer-horizon support. It compares control and treatment across three seeds. The metric is `val_bpb`, lower is better.

| Seed | Control best@100 ↓ | Treatment best@100 ↓ | Control AUC@100 ↓ | Treatment AUC@100 ↓ |
|---:|---:|---:|---:|---:|
| 60 | 1.052951 | 1.035115 | 1.079981 | 1.037156 |
| 63 | 1.033740 | 1.028692 | 1.044044 | 1.030216 |
| 72 | 1.035185 | 1.028046 | 1.036957 | 1.029097 |

Treatment wins all three seeds on best@100 and AUC@100 in this table. The mean endpoint delta reported by the source table is 0.010008 bpb in favor of treatment. This supports the possibility that early guidance can translate into longer-horizon endpoint gains. Because part of this table comes from legacy supporting runs and only one seed is identified as post-patch request-isolated primary, it should be used as supporting evidence rather than the sole main claim.

### 5.3 Process-control evidence

The curated 10-round nanoGPT process table compares `CONTROL_FREE` and `FULL_BRIEF_FREE` across four matched seeds. It supports the process-control mechanism.

| Arm | n | best val bpb mean ↓ | invalid proposal mean ↓ | repeat failed-route mean ↓ | route entropy mean |
|---|---:|---:|---:|---:|---:|
| `CONTROL_FREE` | 4 | 4.0532 | 0.0750 | 0.0500 | 1.0716 |
| `FULL_BRIEF_FREE` | 4 | 3.9126 | 0.0250 | 0.0500 | 0.4886 |

The full-brief arm reduces the mean invalid proposal rate and improves the mean endpoint score in this curated setting. The lower route entropy suggests more focused search. This supports the mechanism that EGAB changes downstream route behavior, but this table does not isolate free-text from structured policy.

### 5.4 Cross-task support: ProteinBinding

On an AutoSOTA-derived ProteinBinding task, EGAB was evaluated under a paired 3-round budget using per-interface Pearson as the metric. Higher is better.

| Setting | Pairs | Wins | Mean treatment-control delta | 95% t interval | Crashes C/T |
|---|---:|---:|---:|---:|---:|
| ProteinBinding V6 execution-guardrails | 5 | 5/5 | +0.032773 | [+0.020135, +0.045411] | 3/0 |

This result supports a task-specific route-prior and proposal-robustness benefit. It also shows the importance of guardrails: earlier ProteinBinding runs diagnosed weak retrieval coverage and overly conservative route recommendations. The V6 result should be used as cross-task support, not as a universal endpoint claim.

### 5.5 Negative and mixed evidence: BinaryClassEval

BinaryClassEval provides an important negative result. It uses five matched seeds and five rounds per arm, with target subgroup net benefit as the metric. Higher is better.

| Setting | Pairs | Treatment wins | Mean Δbest@5 | 95% t interval | Mean ΔAUC@5 | Crashes C/T |
|---|---:|---:|---:|---:|---:|---:|
| BinaryClassEval V17 | 5 | 2/5 | -0.003874 | [-0.011657, 0.003910] | -0.002490 | 0/0 |

This result does not support reliable endpoint improvement on BinaryClassEval. It is useful because it constrains the paper claim: EGAB can improve search behavior and selected task outcomes, but it is not a universal performance booster. The negative result also suggests that retrieval quality and route fit are critical; adding a brief is insufficient if the brief does not identify routes that match the benchmark's actual improvement surface.

### 5.6 Component ablation

The component ablation compares no document, search-only evidence, full brief, and irrelevant brief conditions. The available table is exploratory because only part of the seed set is complete.

| Seed | Arm | Rounds | Valid | best val bpb ↓ | Complete |
|---:|---|---:|---:|---:|---|
| 73 | no document | 28 | 24 | 1.106195 | False |
| 73 | search only | 30 | 28 | 1.031744 | True |
| 73 | full brief | 30 | 30 | 1.031937 | True |
| 73 | irrelevant brief | 4 | 2 | 1.105501 | False |

For seed 73, both search-only and full-brief conditions strongly outperform no-document and irrelevant-brief conditions. This suggests that task-relevant evidence matters and that generic extra context is not sufficient. However, search-only is slightly better than full brief on this seed, and several arms are incomplete. Therefore this component table should be reported as exploratory and should not be used to claim that full policy compilation is always better than retrieval alone.

### 5.7 Summary of empirical support

Across the current evidence, the most defensible empirical claim is:

> EGAB can improve early search efficiency and process controllability under matched budgets, with task-specific endpoint gains on nanoGPT and ProteinBinding, but the effect is heterogeneous and not universally positive.

This claim is supported by the six-seed three-arm nanoGPT experiment, longer-horizon nanoGPT support, process-control evidence, and ProteinBinding cross-task support. It is constrained by the BinaryClassEval negative result and the incomplete component ablation.

## 6. Discussion

The results support EGAB as a prior-construction and search-steering mechanism, not as a universal endpoint-improvement recipe. This distinction is central to the paper. Autonomous research agents are stochastic search systems, so an evidence-guided prior can help in at least three ways: it can focus early exploration, reduce invalid or repeated actions, and expose why a route was recommended. These effects may appear before final endpoint metrics improve, especially under short budgets or noisy tasks.

### 6.1 Why the main result is an efficiency result

The six-seed nanoGPT experiment is the cleanest current evidence because it directly compares no brief, free-text brief, and verified policy under matched seeds and equal five-round budgets. The verified-policy arm has the best mean best@5 and the best mean AUC-best@5. Its AUC-best@5 advantage is stronger than its final best@5 advantage, especially against free-text. This pattern matches the expected mechanism: EGAB should primarily improve early search trajectory and budget efficiency, not necessarily dominate the final endpoint in every seed.

The median best@5 result also matters. Free-text has a slightly better median endpoint than verified policy, while verified policy has better mean AUC and wins AUC against free-text in 5/6 seeds. This suggests that structured policy can improve average search trajectory while still being sensitive to seed-level route fit. A strong paper should report both observations rather than collapsing them into a single win/loss statement.

### 6.2 Why negative results strengthen the argument

BinaryClassEval is not an embarrassment to hide; it is evidence that EGAB is not merely a generic context-length trick. If adding a brief automatically improved every task, the mechanism would be suspect. Instead, BinaryClassEval shows that task fit matters: a prior helps only when retrieval and memo revision identify routes that match the benchmark's actual improvement surface. This result supports the claim that EGAB is a controlled prior interface whose quality can be measured, not a guaranteed performance booster.

ProteinBinding shows the complementary lesson. Earlier versions failed because the brief was too conservative and did not expose enough local public-artifact structure. After execution guardrails and stronger local route grounding, the V6 brief won 5/5 paired runs and reduced crashes. This supports a more precise insight: EGAB's value depends on compiling evidence into executable route policy, including what to try first, what to avoid, and when to pivot.

### 6.3 What the component ablation currently shows

The component ablation suggests that task-relevant evidence matters: search-only and full-brief conditions are far better than no-document and irrelevant-brief conditions on the most usable seed. However, search-only is slightly better than full brief in that partial table, and several arms are incomplete. The correct interpretation is not that policy compilation is always superior to retrieval. The correct interpretation is that retrieval relevance is necessary, while structured policy adds value only when the compilation step preserves useful route evidence without over-constraining exploration.

### 6.4 Reviewer-facing interpretation

The main reviewer risk is that EGAB could be dismissed as prompt engineering. The response is to emphasize the artifact contract: EGAB produces a reviewed memo, a machine-checkable `policy_ir.json`, an agent brief, arm manifests, artifact hashes, and post-run route audits. These artifacts make the prior inspectable and make the ablation falsifiable. The experiments then ask whether this prior changes search behavior under matched budgets. Endpoint score is reported, but it is not the only evidence.

The second reviewer risk is that human-in-the-loop is overstated. The current paper should avoid claiming independent human validation unless real independent human edits or scores are added. When GPT revises the memo, the paper should call it proxy review or model-assisted review. This does not invalidate the method; it simply narrows the claim to an auditable review bridge rather than a validated human-expert process.

## 7. Limitations

### 7.1 Endpoint gains are heterogeneous

The current evidence does not support universal endpoint superiority. EGAB improves selected nanoGPT and ProteinBinding outcomes, but BinaryClassEval is mixed or negative. The paper should present this as a property of prior-guided search: a prior can accelerate search when it is aligned with the task, but it can also underperform when retrieval is weak, route fit is poor, or the structured policy over-constrains exploration.

### 7.2 Proxy review is not independent human validation

Some runs use GPT-based proxy review instead of independent human reviewer edits. This supports a scalable review bridge, but it does not establish that human experts validated the memo quality. A stronger future version should include independent domain reviewers who edit or score memos before downstream execution.

### 7.3 Component attribution is incomplete

The current component ablation is exploratory. It includes no-document, search-only, full-brief, and irrelevant-brief conditions, but only a subset of arms and seeds are complete. Therefore it can support a qualitative mechanism story—task-relevant evidence matters and irrelevant context is insufficient—but it cannot yet prove that structured policy is consistently better than search-only retrieval.

### 7.4 Process metrics are still partly task-dependent

Metrics such as route adoption, route entropy, invalid proposal rate, and repeat failure rate depend on the route taxonomy and logging fidelity. They are more mechanism-aligned than endpoint score alone, but they require careful implementation. Future benchmark integrations should standardize route labels, brief-read logging, policy-read logging, artifact-hash checks, and valid-run curation before endpoint aggregation.

### 7.5 Benchmark scope remains limited

The current evidence is strongest on AutoResearch-style tasks and AutoSOTA-derived tasks. These are relevant to autonomous research agents, but broader claims require standardized external benchmarks such as MLAgentBench, ScienceAgentBench, MLE-bench, RE-Bench, or PaperBench. The paper should present current external-benchmark integration as future or ongoing validation unless complete matched runs are available.

### 7.6 Longer-horizon and larger-seed evidence is still needed

The six-seed three-arm experiment is credible as a main pilot, but it remains small. The 100-round nanoGPT evidence is supportive, but part of it comes from legacy supporting runs. A stronger version should add more matched seeds, longer horizons, and a fully frozen protocol for no-brief, free-text, and verified-policy arms.

## 8. Claim Boundaries

EGAB can support claims about workflow auditability, prior construction, and process-level changes in autonomous research search. With matched replicated experiments, it may support task-specific claims about search efficiency or endpoint trends. It should not claim universal scientific-discovery improvement, independent human validation without actual independent reviewers, or causal endpoint superiority from unmatched runs.

Paper-safe claim:

> EGAB operationalizes human/literature insight as an auditable pre-run prior for autonomous research agents. In matched experiments, verified policy briefing improves early search-efficiency indicators and selected endpoint outcomes, but gains are task-dependent and require evidence-route fit.

Claims to avoid:

- EGAB is a complete AI scientist.
- EGAB proves universal endpoint improvement.
- Proxy review is equivalent to independent human expert validation.
- Retrieval alone is the causal mechanism.
- Exploratory component ablations prove structured policy superiority.

## 9. Reproducibility

EGAB is designed around artifact-level reproducibility. Each experiment should freeze the task context, evidence pool, review surface, compiled brief, policy IR, arm manifests, artifact hashes, run metadata, and valid-run curation before reporting endpoint metrics. This makes the briefing intervention inspectable rather than hidden inside a prompt.

### 9.1 Artifact chain

The expected reproducibility chain is:

```text
task_context.json
→ retrieval / evidence registry
→ memo_for_review.md
→ reviewed_memo_v2.md
→ policy_ir.json
→ agent_brief.md
→ arm_artifacts/
→ downstream run logs
→ route trajectory audit
→ valid-run curation
→ process and endpoint tables
```

For no-brief controls, the reproducibility requirement is negative: no memo, brief, policy, or evidence artifact should be visible to the downstream agent. For free-text arms, the prose brief should be generated from the same retained evidence pool as the verified-policy arm but without the machine-readable policy. For verified-policy arms, `policy_ir.json` and `agent_brief.md` should be hash-checked and schema-checked before execution.

### 9.2 Valid-run protocol

A run should enter the main table only if it is complete, uses the declared seed and budget, matches the downstream agent/model/backend/evaluator across arms, passes context and artifact-contract checks, and has no forbidden artifact exposure. Runs affected by API failures, stale directories, partial execution, mismatched seeds, unmatched budgets, or artifact contamination should be excluded or moved to diagnostic analysis with explicit reasons.

### 9.3 Reporting checklist

Each reported experiment should include:

- task and benchmark definition;
- downstream agent and model/backend;
- seed set and budget;
- arm definitions and mounted artifacts;
- metric direction and aggregation rule;
- process metrics and endpoint metrics;
- valid-run inclusion and exclusion criteria;
- proxy-review or human-review status;
- claim boundary for the table.

## 10. Ethics and Responsible Use

EGAB is intended to improve auditability and controllability of autonomous research agents, not to remove human responsibility from scientific claims. A briefing artifact can make a route recommendation more transparent, but it does not make the route scientifically correct. Generated memos, policy IRs, and agent briefs should be reviewed before they influence high-stakes scientific, medical, financial, or safety-critical research decisions.

The current experiments use proxy review in some settings. This should not be described as independent human validation. If EGAB is used in domains requiring expert oversight, the review step should involve qualified domain experts and should preserve edit history or review decisions.

EGAB also introduces a risk of giving agents overly persuasive but incorrect priors. The artifact contract mitigates this by preserving evidence IDs, claim boundaries, abstention states, and avoid lists. However, the system can still fail when retrieval is incomplete, evidence is stale, the task context is wrong, or the compiled policy over-constrains exploration. Users should therefore treat EGAB as a decision-support and audit layer, not as an authority.

## 11. Conclusion

Autonomous AI-scientist systems are increasingly capable of proposing, executing, and iterating on research actions, but their starting priors remain under-studied. Human researchers rarely begin from a blank slate; they use insight from literature, domain knowledge, and failure experience to guide early search. EGAB operationalizes this idea as an auditable pre-run prior for autonomous research agents.

The central contribution is an evidence-to-policy briefing interface: task context and retrieved evidence are synthesized into a reviewable memo, revised by a human or proxy reviewer, and compiled into an agent-readable brief and optional machine-checkable policy IR. This separates EGAB from ordinary literature retrieval, survey generation, and prompt-only context injection.

Empirically, the current evidence supports a conservative claim. In a matched six-seed nanoGPT experiment, verified policy briefing improves mean early-budget search performance and AUC-best@5 relative to no brief and free-text briefing, though endpoint effects remain heterogeneous. Longer-horizon nanoGPT results and ProteinBinding support show task-specific endpoint and robustness gains, while BinaryClassEval demonstrates that the method does not universally improve benchmark scores. These mixed results sharpen the main insight: the value of an AI-scientist prior depends on evidence-route fit, policy quality, and downstream compliance.

EGAB should therefore be evaluated as a mechanism for making scientific-agent search more directed, auditable, and experimentally comparable. Future work should expand standardized external benchmarks, add independent human review, strengthen component attribution, and test longer-horizon matched runs. The broader research question remains important: not whether agents should receive more text, but how human and literature insight should be transformed into reliable priors for autonomous scientific search.
