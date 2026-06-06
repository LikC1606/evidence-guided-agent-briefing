# Evidence-Guided Agent Briefing: Human Insight Priors for AI-Scientist Search

## Abstract

Recent autonomous AI-scientist systems aim to automate closed-loop scientific research, spanning hypothesis generation, code modification, experiment execution, result analysis, and iterative refinement. Across this literature, the recurring pattern is a closed-loop search workflow: systems start from an initial task and context state, use scientific knowledge or existing results to propose candidate research routes, observe experimental or evaluator feedback, and use that feedback to decide what to attempt next. We analyze this workflow, as an abstraction, as a prior-guided sequential search process and study the pre-execution prior in that loop. We define an insight prior as task-relevant human or literature-derived knowledge supplied before autonomous execution to improve the directionality of early search without encoding final outcomes. Such priors may originate from a researcher's domain insight, a systematic synthesis of literature priors, or both. We introduce Evidence-Guided Agent Briefing (EGAB), a pre-execution insight-prior interface and evidence-to-policy compiler for autonomous research agents. EGAB grounds task context, retains evidence, constructs a reviewable memo, and compiles the reviewed memo into `agent_brief.md` and, for structured conditions, a machine-checkable `policy_ir.json`. These artifacts record route candidates, evidence IDs, risks, pivot rules, avoid lists, abstention conditions, and claim boundaries. EGAB is designed to be mounted in front of DeepScientist-style closed-loop systems without changing the downstream agent, task package, evaluator, budget, or allowed edit surface. This makes artifact-isolated matched prior ablations possible, including no brief, search-only context, free-text briefing, verified policy briefing, and irrelevant briefing. We evaluate EGAB with warm-start mechanism metrics that measure rounds-to-target, cost-to-target, AUC-over-budget, route adoption, invalid proposals, pivot behavior, and artifact compliance, alongside benchmark-native endpoint metrics. The final evaluation is organized around the three DeepScientist paper task families: Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection, supported by internal controlled optimization experiments. Matched experiments test whether verified briefing reaches cold-start target quality in fewer rounds, while negative and heterogeneous outcomes demonstrate that gains depend on evidence-route fit. EGAB is not a full AI scientist; it is a method for making the priors that initialize autonomous scientific search explicit, auditable, and experimentally comparable.

## 1. Introduction

Recent autonomous AI-scientist systems aim to automate closed-loop scientific research. They can propose hypotheses, inspect literature or task files, modify code, execute experiments, analyze observations, and iterate.

Despite substantial architectural variation, these systems share a common operational form. They start from an initial task and context state, use scientific knowledge or existing results to propose candidate research routes, execute or evaluate those routes, and use experimental or evaluator feedback to decide what to attempt next.

We analyze this workflow as a prior-guided sequential search process. In this formulation, the prior is the information available before a run accumulates new task-specific observations, and subsequent actions are conditioned on both that prior and the results observed during the run.

The analogy to Bayesian optimization is conceptual rather than algorithmic. We do not claim that current AI-scientist systems implement formal Bayesian inference or maintain an explicit posterior. Rather, we use the analogy to emphasize a shared property of expensive sequential search: early behavior can be strongly shaped by the prior available before sufficient new evidence has been observed.

This starting information state remains under-studied. Most work improves agent architectures, tools, memory, reflection, or benchmark environments. Less attention is paid to the prior supplied before the first autonomous action.

This omission is consequential because human research rarely begins from an unconstrained cold start. Researchers use domain expertise, systematic literature synthesis, prior failed attempts, metric knowledge, and boundary conditions to form provisional beliefs about where search should begin and what should be avoided.

We define this belief as an insight prior: task-relevant knowledge supplied before autonomous execution to improve the directionality of early search without determining the final answer. An insight prior may originate from a researcher's own domain judgment, from a systematic synthesis of literature priors, or from both.

The central question of this paper is whether such insight priors can be made experimentally observable. Can they be constructed before execution, exposed to an agent through auditable artifacts, isolated from control conditions, and evaluated under matched budgets?

Existing systems make this question difficult to answer. AI-scientist and co-scientist platforms often use literature, memory, human goals, feedback, and tool access at the same time. When performance changes, the source of the change is therefore ambiguous.

An observed score improvement may arise from better retrieval, longer context, stronger tools, different agent control logic, benchmark-specific prompt tuning, or the prior itself. A rigorous study requires separating the prior channel from the rest of the agent system.

We introduce Evidence-Guided Agent Briefing (EGAB), a pre-execution insight-prior interface for autonomous research agents. EGAB converts task context and retained evidence into a reviewable memo, then compiles the reviewed memo into agent-facing artifacts.

The method has two design constraints. First, the downstream agent remains autonomous: the briefing initializes and constrains search, but it does not encode hidden endpoint outcomes or final solutions. Second, the briefing must be inspectable before execution.

EGAB therefore produces an agent-facing `agent_brief.md` and, in the structured arm, a machine-checkable `policy_ir.json`. The policy records route candidates, evidence IDs, priorities, risks, pivot rules, avoid lists, abstention conditions, and claim boundaries.

This turns informal prompt-level conditioning into a reproducible intervention. The intervention can be hash-checked, schema-checked, mounted or withheld by arm, and audited after the run.

EGAB also defines a matched-prior ablation protocol. The same downstream agent can run with `NO_BRIEF`, `SEARCH_ONLY`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`, or `IRRELEVANT_BRIEF` while holding task, seed, budget, evaluator, and allowed edit surface fixed.

The evaluation separates mechanism evidence from endpoint evidence. Mechanism metrics test whether the prior changed behavior: route adoption, invalid proposals, repeated failures, pivot latency, artifact compliance, and time-to-valid-candidate.

Endpoint metrics test whether those behavioral changes translate into benchmark-native outcomes such as best-so-far score and area under the budget curve. Endpoint claims require matched seeds, equal budgets, valid-run curation, and artifact isolation.

This paper makes four contributions.

1. We identify pre-run insight priors as an under-studied experimental variable in AI-scientist search.
2. We propose EGAB, an evidence-to-policy compiler that transforms reviewed human/literature insight into auditable briefing artifacts.
3. We define an artifact-isolated ablation protocol that distinguishes no prior, retrieval-only context, prose briefing, structured policy briefing, and irrelevant context.
4. We define a warm-start evaluation package with mechanism metrics, endpoint metrics, valid-run curation, and direct/proxy claim boundaries; empirical endpoint claims are reported only where matched evidence supports them.

Our claim is deliberately bounded. EGAB is not a full AI scientist and does not assert universal endpoint improvement. It contributes a way to study, audit, and compare the priors that initialize autonomous scientific search.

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

EGAB is a pre-execution prior-construction layer for autonomous research agents. It is intended to sit immediately before a closed-loop system such as DeepScientist. Given a research task, EGAB retrieves and organizes relevant evidence, produces a human-readable memo, incorporates revision, and compiles the result into downstream agent artifacts. The downstream agent is still responsible for proposing and executing research actions. EGAB only initializes that search with an auditable prior.

### 3.1 Problem formulation

Let `D` denote the downstream AI-scientist system, such as DeepScientist. Let `T` denote the task context exposed to that system: objective, benchmark, metric, allowed edit surface, forbidden actions, budget, resource limits, and success rule. Let `E` denote the retained evidence pool from scholarly papers, documentation, GitHub repositories, local project artifacts, and task-visible public data diagnostics. Let `M` denote a reviewed memo that synthesizes task context and evidence into route candidates, failure modes, metric constraints, and claim boundaries. Given `T`, `E`, and `M`, EGAB produces an agent-facing brief `A`, an optional machine-readable policy `P`, and isolated arm artifacts `I`.

The downstream system `D` is held fixed across experimental arms. EGAB changes only the pre-execution information state supplied to `D`. This is the causal unit of study: whether an explicit insight prior, provided before the first autonomous action, changes the trajectory and outcomes of downstream scientific search.

The target property is not to prove that a route will improve endpoint score. The target property is that the starting prior supplied to the downstream agent is inspectable, evidence-linked, and comparable across ablation arms.

### 3.2 Pipeline

The intended dataflow is:

```text
DeepScientist task package
+ public task evidence
+ researcher or proxy insight
-> reviewed memo
-> agent-readable brief / policy
-> DeepScientist autonomous research search
-> public-dev evaluation and trace audit
```

EGAB implements this dataflow through five stages.

1. **Project and task grounding.** EGAB first reads local project context and task-visible files to identify the benchmark contract, evaluation metric, data constraints, allowed edits, forbidden edits, available budget, baseline regime, and resource limits. This step prevents retrieval from being driven only by generic keywords.
2. **Context-driven evidence acquisition.** EGAB formulates targeted questions from the grounded task context, then searches scholarly sources, documentation, GitHub projects, and local artifacts. Retained evidence is normalized into evidence cards with stable identifiers, source type, task-linked summaries, and relevance labels such as support, contradiction, limitation, or implementation relevance.
3. **Memo construction and review.** EGAB synthesizes retained evidence and project constraints into a human-readable memo. The memo records route candidates, route-fit analysis, failure-mode evidence, baseline or metric evidence, claim-boundary evidence, and open risks. A human reviewer or proxy reviewer may promote, demote, constrain, or reject memo recommendations. If a model performs this step, it should be described as proxy review, not independent human validation.
4. **Policy and brief compilation.** EGAB compiles the reviewed memo into an agent-facing brief and, when the structured arm is used, a machine-readable `policy_ir.json`. The brief is compact execution guidance for the downstream agent. The policy exposes route clusters, evidence links, review actions, pivot rules, avoid lists, abstention state, known failure modes, and claim boundaries.
5. **Verification and arm isolation.** EGAB verifies schema validity, evidence references, artifact manifests, expected hashes, claim boundaries, and no-brief isolation before downstream execution. After execution, EGAB can audit route trajectories and curate valid runs, but post-run endpoint outcomes must not be fed back into treatment artifacts for the same ablation.

### 3.3 DeepScientist integration

In the DeepScientist integration, EGAB is implemented as a mountable prior layer. Each run starts from a fresh benchmark workspace. The `NO_BRIEF` arm receives only the benchmark package and default DeepScientist instructions. The `FREE_TEXT_BRIEF` arm receives a natural-language brief derived from the retained evidence. The `VERIFIED_POLICY_BRIEF` arm receives both `agent_brief.md` and `policy_ir.json`.

This integration is intentionally non-invasive. EGAB does not modify the DeepScientist controller, evaluator, scoring script, public-dev split, hidden replay protocol, or allowed edit surface. It only controls which prior artifact is visible before execution. As a result, endpoint differences can be interpreted as matched prior effects only after validating artifact isolation, equal budgets, and identical downstream configuration.

For DeepScientist-style validation, task-family names are kept separate from local asset or track identifiers. Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection are the paper-facing task families. AISB/NLPCC labels such as `T1`, `T3`, or catalog IDs such as `B4`, `B6`, and `B8` are reported only as proxy or asset identifiers unless the corresponding DeepScientist task package is actually installed and run.

### 3.4 Artifact surfaces

The design separates four surfaces that are often conflated in prompt-based systems.

| Surface | Representative artifact | Reader | Purpose | Paper-facing discipline |
|---|---|---|---|---|
| Evidence surface | `evidence_registry.json`, retrieval summaries, source notes | Method auditor | Record what information was retained and why it is task-relevant. | Evidence supports route consideration, not endpoint proof by default. |
| Review surface | `memo_for_review.md`, `reviewed_memo_v2.md` | Human or proxy reviewer | Allow route recommendations, risks, and weak evidence to be corrected before downstream use. | Proxy review must not be reported as independent human validation. |
| Policy surface | `policy_ir.json` | Verifier and analysis scripts | Make route priors, evidence IDs, pivot rules, avoid rules, abstention, and claim boundaries machine-checkable. | Policy confidence is not benchmark score. |
| Agent surface | `agent_brief.md`, optional legacy `agent_context.md` | Downstream research agent | Provide compact operational guidance before free optimization. | The brief supplies priors and constraints but must not hard-code hidden endpoint-derived solutions. |

### 3.5 Policy IR

The structured arm uses `policy_ir.json` as the authoritative audit object for the compiled route policy. Its fields include the contract version, source, task, task context, evidence cards, route clusters, route taxonomy, review actions, pivot rules, avoid list, known failure modes, claim boundaries, abstention decision, and generated artifact pointers.

Route clusters are policy-level route priors. Each non-abstaining route should link to supporting evidence IDs and should state the route family, priority, and task fit. Pivot rules specify when the downstream agent should move away from a route, while avoid lists encode evaluator, data, seed, budget, or allowed-edit constraints. Abstention is valid when evidence is too thin, contradictory, unrelated to the benchmark, or incompatible with task constraints.

The verifier checks that required fields exist, evidence IDs are referenced correctly, route taxonomy is compatible with the task context, claim boundaries are present, arm manifests are consistent, and no-brief isolation is preserved. The verifier does not prove evidence truth, route optimality, endpoint superiority, or absence of all hidden contamination outside the recorded artifact contract.

### 3.6 Ablation artifact contract

EGAB's evaluation relies on arm-specific artifact isolation. Each arm must expose only the artifacts allowed by its contract.
The executable contract is maintained in [artifact-isolation-contract.md](artifact-isolation-contract.md) and is treated as the source of truth for mount rules, read-order expectations, pre-run checks, post-run audits, and exclusion rules.

| Arm | Mounted artifacts | Purpose | Required invariant |
|---|---|---|---|
| `NO_BRIEF` | Empty declaration only | Cold-start baseline. | No memo, evidence registry, brief, policy, or EGAB arm artifact may be exposed. |
| `SEARCH_ONLY` | Search results or evidence summaries without reviewed memo or compiled policy | Isolate retrieval value. | No reviewed memo or `policy_ir.json`; evidence should be task-relevant and leakage-safe. |
| `FREE_TEXT_BRIEF` | Prose brief derived from the same retained evidence | Control for information content without verified policy structure. | Must not mount `policy_ir.json`; should share evidence fingerprint with the structured arm. |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` and `policy_ir.json` | Test whether structured policy improves controllability and auditability beyond prose evidence. | Must pass schema, evidence-link, claim-boundary, manifest, and hash checks. |
| `IRRELEVANT_BRIEF` | Plausible but task-irrelevant brief | Negative control for generic extra context. | Should not contain task-specific evidence or hidden benchmark information. |

This contract is central to the causal interpretation. If the free-text and structured arms use different evidence pools, the comparison confounds evidence amount with policy structure. If the control arm sees treatment artifacts, the comparison is contaminated. If post-run endpoint outcomes are used to regenerate the treatment brief, the result is post-hoc and cannot support a clean prior-effect claim.

## 4. Evaluation Plan

The evaluation treats prior quality as the manipulated variable. The downstream agent, benchmark task, budget, seed, and scoring metric should be held fixed wherever possible. The paper uses a two-level evaluation design. DeepScientist AISB-style tasks provide the external validation surface, while internal controlled tasks provide higher-replication mechanism evidence.
The target-lock rules, warm-start summary table, mechanism table, paired-delta table, and valid-run curation template are maintained in [warm-start-table-templates.md](warm-start-table-templates.md). The concrete target pre-registration checklist is maintained in [target-lock-pre-registration.md](target-lock-pre-registration.md). The no-GPU analysis interface and mock dry-run path are maintained in [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md); dry-run outputs are interface checks, not experimental results.

The GPU launch budget and stop rules are maintained in [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md). Conservative result wording for mixed, weak, censored, proxy-only, unavailable, or contaminated runs is maintained in [failure-result-writing-templates.md](failure-result-writing-templates.md). These documents are protocol guardrails and do not introduce endpoint claims.

| Arm | Interpretation |
|---|---|
| `NO_BRIEF` | Cold-start autonomous search with no EGAB artifact exposure. |
| `SEARCH_ONLY` | Retrieved evidence is available, but no reviewed memo or compiled policy is supplied. |
| `FREE_TEXT_BRIEF` | Human/literature insight is supplied as unstructured prose. |
| `VERIFIED_POLICY_BRIEF` | Human/literature insight is compiled into structured agent-readable policy. |
| `IRRELEVANT_BRIEF` | Negative control for generic extra context. |

Primary process metrics should include brief-read rate, policy-read rate, route adoption, invalid-action or crash rate, time-to-first-valid-attempt, valid-submission rate, evaluator-pass rate, and contamination checks. Endpoint metrics should use benchmark-native scores and budgeted summaries such as best-so-far at checkpoints and area under the budget curve. Endpoint gains should be interpreted only when process metrics show that the prior was actually read and plausibly affected the search.

The DeepScientist task families should be reported side by side rather than averaged into a single headline score. Agent Failure Attribution tests whether EGAB can warm-start reasoning about agent failure causes. LLM Inference Acceleration tests whether EGAB can warm-start optimization over throughput and latency-performance tradeoffs. AI Text Detection tests whether EGAB can warm-start detector-route selection under benchmark-native validity and endpoint constraints.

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

The final experiment design uses DeepScientist as the external validation anchor. EGAB is evaluated as a prior layer mounted before a fixed downstream AI-scientist loop. Internal controlled experiments remain important, but their role is now mechanistic: they explain how insight priors change search behavior under matched budgets. ProteinBinding and BinaryClassEval are retained as auxiliary positive and negative evidence rather than substitutes for DeepScientist validation.

### 5.1 DeepScientist AISB external validation

The main external evaluation contains the three DeepScientist paper task families. The core comparison uses the same three arms in each task family: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`. The downstream DeepScientist-style system, task package or explicitly labeled proxy package, evaluator, model/backend, budget, and workspace initialization protocol are held fixed within each matched repeat.
The direct/proxy/unavailable task-family mapping is locked in [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md); paper tables should separate `task_family`, `asset_label`, and `proxy_track`.

| Benchmark | Paper role | Primary metric | Repeats | Expected interpretation |
|---|---|---|---:|---|
| Agent Failure Attribution | Reasoning and attribution warm-start | rounds-to-baseline@K attribution score; valid reasoning or attribution output rate | 3-5 | Tests whether EGAB reaches cold-start attribution quality in fewer rounds. |
| LLM Inference Acceleration | Optimization warm-start | cost-to-target throughput or latency-performance score | 3-5 | Tests whether EGAB improves early search over acceleration routes. |
| AI Text Detection | Detector-design warm-start | AUC-over-budget and rounds-to-baseline@K detector score | 3-5 | Tests whether EGAB improves early route selection for text detection. |

The preferred matrix is 45 runs: three task families, three arms, and five repeats. If compute is limited, each task family may begin with three matched repeats, but at least one task family should receive five repeats to support the main warm-start efficiency claim.

All proxy or public-dev results must be labeled as such unless the exact DeepScientist task package and official evaluator are used. Public main-branch tracks such as `T1` or `T3`, and catalog IDs such as `B4`, `B6`, and `B8`, must not be renamed as DeepScientist paper task-family results.

### 5.2 Agent Failure Attribution warm-start validation

Agent Failure Attribution tests whether an evidence-guided prior can reduce the rounds needed to identify or explain agent failure causes. The primary outcome is rounds-to-baseline@K attribution quality. Secondary outcomes include valid attribution output rate, invalid reasoning rate, evaluator pass, and whether the downstream agent reads the mounted brief before substantive reasoning.

If only an AISB/NLPCC public-main reasoning or engineering track is available, it should be reported as a proxy for this task family, not as the original DeepScientist Agent Failure Attribution benchmark.

### 5.3 LLM Inference Acceleration warm-start validation

LLM Inference Acceleration tests whether EGAB improves early optimization over acceleration routes. The primary outcome is cost-to-target or rounds-to-baseline@K throughput and latency-performance. Secondary outcomes include valid optimization proposal rate, evaluator pass, route adoption, invalid-action rate, and whether the brief helps the agent avoid benchmark-invalid acceleration changes.

A positive result would support the claim that EGAB improves warm-start efficiency for optimization-style research tasks. A null or mixed result would indicate that pre-run priors are insufficient when the downstream system fails at implementation, measurement, or evaluator compliance. If only a local proxy is available, the paper should report it as proxy evidence and leave direct DeepScientist result fields blank.

### 5.4 AI Text Detection warm-start validation

AI Text Detection tests whether EGAB improves early detector-route selection. The primary outcome is AUC-over-budget or rounds-to-baseline@K detector quality. Secondary outcomes include valid detector submission rate, evaluator pass, latency or cost constraints, invalid-output rate, and whether the brief changes route selection among detection strategies.

A weak or null result is acceptable only after the task is evaluated under the same warm-start protocol as the other task families. It would define the boundary of EGAB on detector-design or route-prior tasks. It should not be pre-labeled as a negative-control task before the run.

### 5.5 AISB/NLPCC public proxy evidence

The current executable T3 strict cohort is retained as AISB/NLPCC public-main proxy evidence, not as a DeepScientist paper-task result. It supports process and auditability claims under a public proxy task and must not be renamed as Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection.

| Arm | n | Mean final score | Std | Wins by seed | Valid submissions |
|---|---:|---:|---:|---:|---:|
| `NO_BRIEF` | 3 | 0.7407 | 0.0083 | 0/3 | 3/3 |
| `FREE_TEXT_BRIEF` | 3 | 0.7437 | 0.0086 | 2/3 | 3/3 |
| `VERIFIED_POLICY_BRIEF` | 3 | 0.7390 | 0.0101 | 1/3 | 3/3 |

The run protocol confirms artifact isolation: no-brief runs do not read EGAB artifacts, free-text runs first read `free_text_brief.md`, and verified-policy runs first read `agent_brief.md` followed by `policy_ir.json`. Endpoint scores are descriptive under `n=3`; free text has the highest mean, while verified policy improves auditability and route-control observability but can underperform when the preferred route is unavailable.

### 5.6 Internal mechanism evidence: nanoGPT

The main internal mechanism experiment evaluates EGAB on an AutoResearch nanoGPT free-route optimization task. The downstream agent optimizes validation bits-per-byte (`val_bpb`; lower is better). The protocol uses six matched seeds, a shared canonical baseline per seed, and five candidate rounds per arm. The three arms are `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF_ROUTEFIX_V3`.

| Arm | n | best@5 mean | best@5 median | AUC-best@5 mean | AUC-best@5 median | crash mean |
|---|---:|---:|---:|---:|---:|---:|
| `NO_BRIEF` | 6 | 4.120341 | 4.124578 | 4.212835 | 4.218814 | 0.333333 |
| `FREE_TEXT_BRIEF` | 6 | 4.059050 | 4.062086 | 4.166783 | 4.149195 | 0.000000 |
| `VERIFIED_POLICY_BRIEF_ROUTEFIX_V3` | 6 | 4.028895 | 4.065529 | 4.110701 | 4.130338 | 0.000000 |

`VERIFIED_POLICY_BRIEF_ROUTEFIX_V3` has the best mean best@5 and the best mean AUC-best@5. Paired comparisons show that the verified policy arm wins best@5 in 4/6 seeds against `NO_BRIEF` and 3/6 seeds against `FREE_TEXT_BRIEF`. It wins AUC-best@5 in 4/6 seeds against `NO_BRIEF` and 5/6 seeds against `FREE_TEXT_BRIEF`.

| Comparison | Metric | Mean delta in favor of V3 | Bootstrap 95% CI | Wins |
|---|---|---:|---:|---:|
| V3 vs `NO_BRIEF` | best@5 | 0.091445 | [-0.036779, 0.261837] | 4/6 |
| V3 vs `NO_BRIEF` | AUC-best@5 | 0.102135 | [0.011713, 0.203977] | 4/6 |
| V3 vs `FREE_TEXT_BRIEF` | best@5 | 0.030155 | [-0.070585, 0.137524] | 3/6 |
| V3 vs `FREE_TEXT_BRIEF` | AUC-best@5 | 0.056083 | [-0.094527, 0.201622] | 5/6 |

The strongest interpretation is a search-efficiency result. Verified policy improves mean early-budget performance and AUC-best@5, especially relative to no brief. However, endpoint effects remain heterogeneous: `FREE_TEXT_BRIEF` has a slightly better median best@5 than V3, so the result should not be described as decisive final-endpoint dominance.

### 5.6 Supporting and boundary evidence

Longer-horizon nanoGPT evidence provides support for the same mechanism. A separate 100-round table compares control and treatment across three seeds and shows treatment wins on both best@100 and AUC@100 in all three seeds. Because part of this table comes from legacy supporting runs, it should be used as support rather than the sole main claim.

ProteinBinding provides auxiliary positive evidence. In a paired 3-round AutoSOTA-derived task using per-interface Pearson as the metric, the V6 execution-guardrails treatment wins 5/5 pairs with mean treatment-control delta +0.032773 and 95% t interval [+0.020135, +0.045411]. This supports a task-specific route-prior and proposal-robustness benefit, but it should not replace the DeepScientist task-family experiments.

BinaryClassEval provides a useful negative result. Across five matched seeds and five rounds per arm, treatment wins only 2/5 seeds, with mean Delta best@5 -0.003874 and mean Delta AUC@5 -0.002490. This constrains the claim: EGAB is not a universal endpoint booster. A prior helps only when retrieval, route synthesis, and downstream compliance align with the benchmark improvement surface.

### 5.7 Component ablation and empirical claim boundary

The component ablation compares no document, search-only evidence, full brief, and irrelevant brief conditions. The available table is exploratory because only part of the seed set is complete. For the most usable seed, both search-only and full-brief conditions strongly outperform no-document and irrelevant-brief conditions, suggesting that task-relevant evidence matters and generic extra context is insufficient. However, search-only is slightly better than full brief on that seed, and several arms are incomplete. The component table should therefore be reported as exploratory rather than proof that structured policy is always better than retrieval alone.

Across the current evidence, the defensible empirical claim is:

> EGAB can make the pre-run prior in autonomous research search explicit, auditable, and experimentally comparable. In matched internal experiments it improves early search-efficiency indicators on selected tasks. In DeepScientist-style external validation, proxy evidence demonstrates clean artifact isolation and measurable route/audit effects, while direct task-family claims require Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection runs with task identities stated explicitly.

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

The full reviewer-defense matrix and GPU launch handoff are maintained in [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md). That document is a protocol guardrail rather than an experimental result.

## 7. Limitations

### 7.1 Endpoint gains are heterogeneous

The current evidence does not support universal endpoint superiority. EGAB improves selected nanoGPT and ProteinBinding outcomes, but BinaryClassEval is mixed or negative. The paper should present this as a property of prior-guided search: a prior can accelerate search when it is aligned with the task, but it can also underperform when retrieval is weak, route fit is poor, or the structured policy over-constrains exploration.

### 7.2 Proxy review is not independent human validation

Some runs use GPT-based proxy review instead of independent human reviewer edits. This supports a scalable review bridge, but it does not establish that human experts validated the memo quality. A stronger future version should include independent domain reviewers who edit or score memos before downstream execution.

### 7.3 Component attribution is incomplete

The current component ablation is exploratory. It includes no-document, search-only, full-brief, and irrelevant-brief conditions, but only a subset of arms and seeds are complete. Therefore it supports a qualitative mechanism story: task-relevant evidence matters and irrelevant context is insufficient. It does not yet prove that structured policy is consistently better than search-only retrieval.

### 7.4 Process metrics are still partly task-dependent

Metrics such as route adoption, route entropy, invalid proposal rate, and repeat failure rate depend on the route taxonomy and logging fidelity. They are more mechanism-aligned than endpoint score alone, but they require careful implementation. Future benchmark integrations should standardize route labels, brief-read logging, policy-read logging, artifact-hash checks, and valid-run curation before endpoint aggregation.

### 7.5 DeepScientist asset and proxy scope

DeepScientist is the intended external validation anchor, but the paper must distinguish exact DeepScientist task-family packages from public main-branch proxy tracks and local catalog IDs. Direct DeepScientist claims require the corresponding Agent Failure Attribution, LLM Inference Acceleration, or AI Text Detection task package or an equivalent installed benchmark package. If only `T1`/`T3` public-main tracks or `B4`/`B6`/`B8` catalog IDs are runnable, the results should be labeled as proxy evidence and used to support transfer, process, and auditability claims rather than official DeepScientist endpoint superiority.

### 7.6 Longer-horizon and larger-seed evidence is still needed

The six-seed three-arm experiment is credible as a main pilot, but it remains small. The 100-round nanoGPT evidence is supportive, but part of it comes from legacy supporting runs. A stronger version should add more matched seeds, longer horizons, and a fully frozen protocol for no-brief, free-text, and verified-policy arms.

## 8. Claim Boundaries

EGAB can support claims about workflow auditability, prior construction, and process-level changes in autonomous research search. With matched replicated experiments, it may support task-specific claims about search efficiency or endpoint trends. DeepScientist task-family results should be reported by task rather than averaged into a single headline score. EGAB should not claim universal scientific-discovery improvement, independent human validation without actual independent reviewers, official hidden-leaderboard superiority from public-dev scores, or causal endpoint superiority from unmatched runs.

The paper claim ledger is maintained in [paper-claim-ledger.md](paper-claim-ledger.md). Claims marked planned, proxy-only, or unsupported in that ledger should not be upgraded in the paper without the required evidence.

Paper-safe claim:

> EGAB operationalizes human/literature insight as an auditable pre-run prior for autonomous research agents. In matched internal experiments, verified policy briefing improves early search-efficiency indicators on selected tasks. In DeepScientist-style external validation, the same artifact contract enables controlled prior ablations and traceable process analysis, while endpoint gains remain task-dependent and require evidence-route fit.

Claims to avoid:

- EGAB is a complete AI scientist.
- EGAB proves universal endpoint improvement.
- Proxy review is equivalent to independent human expert validation.
- AISB public-dev or proxy scores are official hidden-leaderboard results.
- Retrieval alone is the causal mechanism.
- Exploratory component ablations prove structured policy superiority.

## 9. Reproducibility

EGAB is designed around artifact-level reproducibility. Each experiment should freeze the task context, evidence pool, review surface, compiled brief, policy IR, arm manifests, artifact hashes, run metadata, and valid-run curation before reporting endpoint metrics. This makes the briefing intervention inspectable rather than hidden inside a prompt.

### 9.1 Artifact chain

The expected reproducibility chain is shown below. GPU-ready bundle requirements and manifest fields are maintained in [gpu-ready-artifact-manifests.md](gpu-ready-artifact-manifests.md).

```text
task_context.json
-> retrieval / evidence registry
-> memo_for_review.md
-> reviewed_memo_v2.md
-> policy_ir.json
-> agent_brief.md
-> arm_artifacts/
-> downstream run logs
-> route trajectory audit
-> valid-run curation
-> process and endpoint tables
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

Autonomous AI-scientist systems are increasingly capable of proposing, executing, and iterating on research actions, but their starting priors remain under-studied. Human researchers rarely begin from a blank slate; they use insight from literature, domain knowledge, and failure experience to guide early search. EGAB operationalizes this idea as an auditable pre-run prior for autonomous research agents and is designed to be mounted before DeepScientist-style closed-loop systems without changing the downstream agent.

The central contribution is an evidence-to-policy briefing interface: task context and retrieved evidence are synthesized into a reviewable memo, revised by a human or proxy reviewer, and compiled into an agent-readable brief and optional machine-checkable policy IR. This separates EGAB from ordinary literature retrieval, survey generation, and prompt-only context injection.

Empirically, the current evidence supports a conservative claim. In a matched six-seed nanoGPT experiment, verified policy briefing improves mean early-budget search performance and AUC-best@5 relative to no brief and free-text briefing, though endpoint effects remain heterogeneous. DeepScientist-style T3 proxy evidence demonstrates clean artifact isolation and traceable prior use, while endpoint superiority remains inconclusive under the current small cohort. Longer-horizon nanoGPT results and ProteinBinding support show task-specific endpoint and robustness gains, while BinaryClassEval demonstrates that the method does not universally improve benchmark scores. These mixed results sharpen the main insight: the value of an AI-scientist prior depends on evidence-route fit, policy quality, downstream compliance, and benchmark surface.

EGAB should therefore be evaluated as a mechanism for making scientific-agent search more directed, auditable, and experimentally comparable. The next empirical step is direct DeepScientist task-family validation on Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection with matched artifacts, equal budgets, and public-dev, proxy, or hidden-replay boundaries stated explicitly. The broader research question remains important: not whether agents should receive more text, but how human and literature insight should be transformed into reliable priors for autonomous scientific search.
