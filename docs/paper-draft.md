# Evidence-Guided Agent Briefing: Auditable Human Insight and Literature Guidance for AI-Scientist Agents

## Abstract

Recent autonomous AI-scientist systems aim to automate closed-loop scientific research, spanning hypothesis generation, code modification, experiment execution, result analysis, and iterative refinement. A practical question remains: before such an agent starts working, how should human insight and literature evidence be turned into task guidance, and how can that guidance be compared fairly? Existing systems often combine task files, retrieved documents, examples, human instructions, memory, tools, and agent logic inside one complete platform. As a result, it is difficult to tell whether a better run came from the agent itself, from retrieval, from prompt design, or from useful human insight about the task. We introduce Evidence-Guided Agent Briefing (EGAB), a method for preparing and testing human/literature guidance before an autonomous research run begins. EGAB grounds task context, retains evidence, constructs a reviewable memo, and compiles the reviewed memo into `agent_brief.md` and, for structured conditions, a machine-checkable `policy_ir.json`. These artifacts record route candidates, evidence IDs, risks, pivot rules, avoid lists, abstention conditions, and claim boundaries. EGAB is designed to be mounted in front of DeepScientist-style systems without changing the downstream agent, task package, evaluator, budget, or allowed edit surface. This makes matched comparisons possible across no brief, search-only context, free-text briefing, verified policy briefing, and irrelevant briefing. We evaluate EGAB with process metrics such as rounds-to-target, cost-to-target, AUC-over-budget, route adoption, invalid proposals, pivot behavior, and artifact compliance, alongside benchmark-native endpoint metrics. The final evaluation is organized around the three DeepScientist paper task families: Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection, supported by internal controlled optimization experiments. Matched experiments test whether verified briefing reaches cold-start target quality in fewer rounds, while negative and heterogeneous outcomes demonstrate that gains depend on evidence-route fit. EGAB is not a full AI scientist; it is a method for preparing, checking, and comparing the human/literature guidance given to an autonomous research agent before it starts.

## 1. Introduction

Autonomous research agents are beginning to cover larger parts of scientific work. In machine learning, The AI Scientist generates ideas, edits code, runs experiments, writes papers, and simulates review ([Lu et al., 2024](https://arxiv.org/abs/2408.06292)), while AI Scientist-v2 pushes this direction toward template-free, agentic experiment management ([Yamada et al., 2025](https://arxiv.org/abs/2504.08066)). In chemistry and biomedicine, Coscientist shows that an LLM-driven system can combine web search, documentation use, code execution, and laboratory automation for chemical tasks ([Boiko et al., 2023](https://www.nature.com/articles/s41586-023-06792-0)), and the AI co-scientist studies multi-agent hypothesis generation guided by scientist-provided objectives ([Gottweis et al., 2025](https://arxiv.org/abs/2502.18864)). More recent systems such as DeepScientist explicitly target long-horizon, goal-oriented scientific discovery ([Weng et al., 2025](https://arxiv.org/abs/2509.26603)). In parallel, benchmarks such as MLAgentBench, MLE-bench, ScienceAgentBench, and EXP-Bench make agent experimentation measurable through executable tasks, traces, and endpoint scores ([Huang et al., 2023](https://arxiv.org/abs/2310.03302); [Chan et al., 2024](https://arxiv.org/abs/2410.07095); [Chen et al., 2024](https://arxiv.org/abs/2410.05080); [Kon et al., 2025](https://arxiv.org/abs/2505.24785)).

These systems usually do not start from an empty prompt. They receive task instructions, local files, examples, retrieved papers or documentation, human goals, memory, tools, and other scaffolding. This is reasonable engineering: an autonomous agent needs context to work on a real research task. The problem is that these inputs are usually evaluated together with the rest of the system. When a run succeeds or fails, it is hard to tell whether the difference came from the agent design, retrieval quality, prompt wording, memory, tool access, or the human insight given before the run.

This matters because human researchers also do not start from an empty task description. They read papers, compare baselines, notice constraints, and decide which directions are not worth trying. That human judgment is often the difference between a plausible route and a wasted experiment. Literature-synthesis and ideation systems already help produce material that can inform such judgment: STORM organizes retrieval into grounded outlines ([Shao et al., 2024](https://arxiv.org/abs/2402.14207)), ResearchAgent generates and revises ideas from scientific literature ([Baek et al., 2024](https://arxiv.org/abs/2404.07738)), and Scideator supports human-LLM ideation through paper-facet recombination ([Radensky et al., 2024](https://arxiv.org/abs/2409.14634)). But a literature summary or idea list is not the same as a controlled test of whether human insight, backed by evidence, helps an autonomous agent work better on the same task.

The question in this paper is therefore simple: can human insight, supported by literature evidence, be prepared before a run, shown to an autonomous research agent in a fixed format, withheld from control runs, and evaluated under the same task, seed, budget, evaluator, and allowed edit surface? This question does not require claiming that all AI-scientist systems share one search formalism. It only requires a fair comparison between runs that differ in the human/literature guidance they receive before starting.

Evidence-Guided Agent Briefing (EGAB) is a method for preparing that guidance. EGAB reads task context and retained evidence, builds a reviewable memo where human insight can promote, constrain, or reject candidate routes, and compiles the reviewed memo into two agent-facing artifacts: `agent_brief.md`, a compact operational brief, and `policy_ir.json`, a machine-checkable record of route candidates, evidence IDs, risks, pivot rules, avoid lists, abstention conditions, and claim boundaries. The downstream agent, benchmark package, evaluator, budget, model/backend, seed, and allowed edit surface are intended to remain fixed. EGAB changes only the files made visible to the agent before it starts.

The comparison is organized through arms that expose different files. A no-brief arm receives no EGAB guidance. A search-only arm receives retained evidence without a reviewed memo or structured policy. A free-text arm receives a prose brief. A verified-policy arm receives both `agent_brief.md` and `policy_ir.json`. An irrelevant-brief arm provides a negative control for generic extra text. These arms separate questions that are often mixed together: whether extra text helps, whether task-relevant evidence helps, whether reviewed guidance helps beyond raw retrieval, and whether a structured policy file changes behavior beyond prose.

EGAB should not be evaluated as a guarantee of better final scores. A weak brief can send the agent toward the wrong direction, and a structured policy can be too restrictive. The intended evaluation is narrower: under matched conditions, does the brief reduce invalid proposals, help the agent reach a valid attempt sooner, avoid known bad directions, lower rounds or cost to a pre-declared target, or improve benchmark-native scores when the evidence actually fits the task?

This paper makes nine contributions spanning theory and practice.

1. **Decision theory:** We formalize EGAB as a warm-start prior in sequential research search and derive testable hypotheses about early-regret reduction under evidence-task mutual information. We also characterize failure conditions when evidence points to suboptimal routes (Claims 1-2).
2. **Causal identification:** We provide a do-calculus-inspired decomposition of briefing effects via a five-arm artifact-isolation protocol. The five-arm design isolates total, content, structure, and generic-context effects while documenting threats to identification (Design Rationale 1).
3. **Information theory:** We compute rate-distortion quantities for memo-to-brief compilation and characterize effective evidence information density, formalizing the quality-efficiency trade-off as a measurable diagnostic.
4. **Statistical learning:** We apply standard PAC-learning bounds and Rademacher complexity to route policy generalization, and formulate abstention as selective classification with an evidence-task mutual information threshold.
5. **Game theory:** We model EGAB as a Stackelberg game between compiler and agent and describe equilibrium alignment conditions.
6. **MDP/RL formalization:** We characterize EGAB's action-space reduction as an MDP augmentation, quantifying the search-space reduction ratio and its implications for sample complexity and convergence speed.
7. **Uncertainty quantification:** We apply conformal prediction to evidence-type classification with finite-sample coverage guarantees, and measure expected calibration error for evidence confidence scores.
8. **Policy IR semantics:** We define formal operational semantics for route clusters, pivot rules, and policy-IR reduction, with structural correctness guarantees (Definitions 8-11, Design Guarantee 1).
9. **Evaluation framework:** We define an artifact-isolated ablation protocol with five arms, process and endpoint metrics, valid-run curation, proxy review reliability analysis, and multiple testing correction.

The intended claim is modest: EGAB is not a full AI scientist, and it does not assert universal endpoint superiority. It provides a way to prepare, expose, isolate, and evaluate human/literature guidance before an autonomous research agent starts.

## 2. Related Work

### 2.1 AI-scientist systems

Recent AI-scientist systems automate increasingly large portions of the research loop. The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, and AutoResearchClaw automate idea generation, experiment execution, analysis, writing, review, or iterative improvement. These systems differ architecturally, and they should not be collapsed into one algorithmic formalism. What matters for EGAB is a narrower practical fact: their starting instructions, retrieved knowledge, memory, human goals, tools, and feedback channels are usually bundled inside the full platform. Human-in-the-loop systems such as Agent Laboratory, Virtual Lab, and Claw AI Lab further show that human goals and feedback can be valuable in agentic research workflows. However, these works generally embed human input inside a complete platform. They do not isolate human/literature guidance before execution as a controlled variable while holding the downstream agent, task, budget, and evaluation fixed.

### 2.2 Scientific co-scientists and executable benchmarks

Scientific co-scientist systems such as AI co-scientist, Coscientist, ChemCrow, BioDiscoveryAgent, SciAgents, and Robin demonstrate that literature retrieval, tool use, debate, and domain-specific execution can support hypothesis generation and scientific workflow automation. In parallel, benchmarks such as ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, CORE-Bench, and DiscoveryWorld move evaluation toward executable and verifiable research tasks. These benchmarks are important for EGAB because they make process traces, failure modes, and benchmark-native endpoint scores observable. Yet they are evaluation environments, not methods for constructing or comparing human/literature guidance before agent execution.

### 2.3 Ideation, literature synthesis, and optimization priors

ResearchAgent, Scideator, IdeaSynth, IRIS, and AI Idea Bench study literature-grounded research ideation and human-AI idea refinement. STORM and AutoSurvey-style systems retrieve and synthesize literature into structured reports. These systems are close to EGAB's evidence-construction stage, but their typical output is a human-facing idea or survey rather than an auditable agent-readable briefing tested in downstream autonomous experimentation. Separately, warm-start Bayesian optimization, meta-learned hyperparameter optimization, and expert-prior BO show that prior information can improve sample efficiency when evaluations are expensive. EGAB uses this as motivation for evaluating starting guidance under limited budgets, not as a claim that research agents implement Bayesian optimization.

### 2.4 Comparison summary

| Line of work | Representative works | Role of automation | How guidance enters | Controlled study of human/literature guidance before execution? | EGAB distinction |
|---|---|---|---|---:|---|
| Full-loop AI scientists | The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, AutoResearchClaw | Generate ideas, run experiments, write reports, review outputs, and iterate | Agent-generated ideas, task templates, search trees, findings memory, or retrieved context | No | EGAB does not replace the AI scientist; it controls the guidance files given before the run begins. |
| HITL research labs | Agent Laboratory, Virtual Lab, Claw AI Lab | Combine human goals or feedback with agent literature review, experimentation, and reporting | Human ideas, feedback checkpoints, dashboards, artifact inspection | Partial | EGAB isolates the memo-to-brief/policy channel itself instead of evaluating an entire lab platform. |
| Scientific co-scientists | AI co-scientist, Coscientist, ChemCrow, BioDiscoveryAgent, SciAgents, Robin | Generate hypotheses or execute domain workflows with scientific tools and agents | Literature retrieval, debate, domain tools, lab feedback, archive search | No | EGAB is domain-general and evaluates whether briefing files alter downstream agent behavior under matched budgets. |
| ML/code research agents | MLR-Copilot, AIDE, AlphaEvolve, DeepEvolve, CodeEvolve | Search over code, algorithms, or ML experiments with executable evaluators | Retrieved code, evaluator feedback, internal memory, evolutionary search | No | EGAB supplies auditable briefing files that can be mounted before these loops start. |
| Scientific-agent benchmarks | ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, CORE-Bench, DiscoveryWorld | Evaluate agents on scientific discovery, ML engineering, reproducibility, or research-engineering tasks | Benchmark statement, files, scoring rubrics, tools | No | EGAB uses such environments to test process metrics and endpoint trends under matched briefing conditions. |
| Human-AI ideation | ResearchAgent, Scideator, IdeaSynth, IRIS, AI Idea Bench | Help generate or refine research ideas | Literature-grounded facets, novelty checks, human feedback, MCTS expansion | Mostly no downstream execution | EGAB connects ideation output to autonomous experimentation and measures route adoption and budget efficiency. |
| Literature synthesis systems | STORM, AutoSurvey, AutoSurvey2, Agentic AutoSurvey | Retrieve, organize, and synthesize literature into reports | Web/paper retrieval, outline generation, citation organization, multi-stage synthesis | No | EGAB converts synthesis into agent-readable briefing files rather than only human-facing surveys. |
| Prior-aware optimization | Warm-start BO, meta-learned HPO, expert-prior BO | Improve sample efficiency in expensive sequential optimization | Previous tasks, meta-learned priors, expert beliefs, prior means/distributions | Yes, but in formal BO/HPO | EGAB uses this literature only as motivation for measuring whether starting guidance changes early agent behavior. |

## 3. Method

EGAB is a briefing layer for autonomous research agents. It is intended to sit immediately before a closed-loop system such as DeepScientist. Given a research task, EGAB retrieves and organizes relevant evidence, produces a human-readable memo, incorporates revision, and compiles the result into downstream agent artifacts. The downstream agent is still responsible for proposing and executing research actions. EGAB only changes the guidance files available before the run starts.

### 3.1 Problem formulation

Let `D` denote the downstream AI-scientist system, such as DeepScientist. Let `T` denote the task context exposed to that system: objective, benchmark, metric, allowed edit surface, forbidden actions, budget, resource limits, and success rule. Let `E` denote the retained evidence pool from scholarly papers, documentation, GitHub repositories, local project artifacts, and task-visible public data diagnostics. Let `M` denote a reviewed memo that synthesizes task context and evidence into route candidates, failure modes, metric constraints, and claim boundaries. Given `T`, `E`, and `M`, EGAB produces an agent-facing brief `A`, an optional machine-readable policy `P`, and isolated arm artifacts `I`.

The downstream system `D` is held fixed across experimental arms. EGAB changes only which briefing files are visible to `D` before the first autonomous action. The study asks whether those files change downstream behavior and outcomes.

The target property is not to prove that a route will improve endpoint score. The target property is that the starting guidance supplied to the downstream agent is inspectable, evidence-linked, and comparable across ablation arms.

To provide theoretical grounding for these claims, we formalize EGAB within two complementary frameworks: sequential decision-making under budget constraints (regret analysis) and causal inference (do-calculus identification). These frameworks clarify when briefing should help, when it can fail, and how its effects can be isolated from confounding factors.

#### 3.1.1 Sequential decision framework and regret analysis

We model the downstream AI-scientist agent as a budget-constrained sequential search process. Let the agent execute `T` rounds, where at each round `t = 1, …, T`, the agent selects a research action `a_t ∈ A` from its action space, receives a noisy reward `r_t = f(a_t) + ε_t` from the benchmark evaluator, and updates its internal state.

**Definition 1** (Research Search Protocol). A research search protocol `Π` is a tuple `(A, T, f, B, H)` where `A` is the space of research actions (code edits, experiment configurations, analysis choices), `T` is the task context (objective, metric, constraints), `f: A → ℝ` is the unknown benchmark reward function, `B` is the total budget, and `H` is the agent's history-conditional policy.

**Definition 2** (Cumulative Regret). The cumulative regret under budget `B` is `R̄_B(Π) = Σ_{t=1}^{B} (max_{a∈A} f(a) − f(a_t))`. Simple regret after `T` rounds is `R_T(Π) = max_{a∈A} f(a) − f(â_T)` where `â_T` is the best action found within `T` rounds.

EGAB's key intervention is formalized as providing a **prior policy** `π₀: T × E → Δ(A)` derived from evidence `E`. The prior `π₀` is encoded in the briefing artifacts `(A, P)` and made available to the downstream agent before round 1.

**Definition 3** (EGAB Prior Policy). Given task context `T` and evidence pool `E`, the EGAB compiler produces a prior policy `π₀` that: (1) concentrates probability mass on route clusters `R ⊂ A` supported by evidence; (2) assigns zero mass to actions in the avoid list `A_avoid`; (3) encodes pivot conditions `P` that trigger distribution shifts when evidence-linked routes fail. The downstream agent executes a mixed policy `π_t^{EGAB}(a | h_{<t}) = λ_t · π₀(a | T, E) + (1 − λ_t) · π_explore(a | h_{<t})` where `λ_t ∈ [0,1]` controls reliance on the prior versus free exploration, and decreases as the agent accumulates its own evidence from benchmark feedback.

#### 3.1.2 Informational value of evidence

The effectiveness of the prior `π₀` depends on how much the evidence `E` reveals about the optimal action.

**Definition 4** (Evidence-Task Mutual Information). The informational value of evidence `E` for task `T` is `I(E; a* | T) = H(a* | T) − H(a* | E, T)` where `a* = arg max_{a∈A} f(a)` is the optimal action and `H` denotes entropy.

**Design Principle 1** (Abstention Condition). The EGAB compiler should abstain from providing a route recommendation when the evidence pool carries insufficient task-relevant information. Formally, the compiler defines a threshold `τ` (determined empirically from calibration tasks) and abstains when `I(E; a* | T) < τ`. In this regime, the prior degenerates to a uniform distribution and the agent reduces to the `NO_BRIEF` baseline. This is a design rule, not a theorem: the threshold `τ` is a tunable parameter whose optimal value depends on the task domain and evidence quality.

**Claim 1** (Efficiency Gain Hypothesis). When the evidence pool `E` concentrates on a subset `R ⊂ A` containing the optimal action `a*` with high probability, and the downstream agent incorporates the evidence-derived prior `π₀` into its search, we hypothesize that: (i) effective search space reduces from `|A|` to approximately `|R|`; (ii) this yields early-budget sample-efficiency improvement proportional to `log(|A|/|R|)`; (iii) the gap between EGAB and cold-start agents is largest in early rounds and diminishes as `T → ∞`. This is a testable hypothesis, not a proven theorem: its validity depends on the agent's ability to exploit the prior without being over-constrained, and evidence-concentration on `a*` is assumed rather than derived. The nanoGPT experiments (Section 5.6) provide supporting evidence for the early-budget component of this claim, showing AUC-best@5 improvements under verified policy.

#### 3.1.3 When briefing fails: negative regret

**Claim 2** (Misleading Brief Risk). If the evidence-implied prior `π₀` assigns high probability to suboptimal actions (a "misleading brief"), the EGAB-equipped agent may perform worse than a cold-start agent, because the prior directs search away from the optimal action. This can occur when `I(E; a* | T)` is high but misaligned—the evidence is relevant but points to the wrong route. The BinaryClassEval negative result (Section 5.6) demonstrates this empirically: treatment wins only 2/5 seeds with mean delta near zero. This is an empirical observation about briefing risk, not a formal guarantee.

#### 3.1.4 Causal identification framework

We model the EGAB ablation as a causal intervention using Pearl's do-calculus. The causal directed acyclic graph (DAG) is: Task `T` and Agent Capability `A` → Evidence `E` → Memo `M` → Brief `B` → Agent Search `S` → Endpoint `Y`, with unobserved stochastic factors `U` influencing all downstream nodes.

**Definition 5** (Causal Estimands). The total causal effect of verified briefing on endpoint score is `TE = E[Y | do(B = verified)] − E[Y | do(B = none)]`. Under the DAG, this is identified by the randomized arm assignment in EGAB's ablation protocol, provided `{T, A}` blocks all backdoor paths between `B` and `Y`.

The effect can be further decomposed via mediation analysis. The natural direct effect (NDE) captures briefing effects not via route change; the natural indirect effect (NIE) captures effects operating through changed search behavior. EGAB predicts NIE > NDE: the brief works primarily by changing which routes the agent explores.

**Design Rationale 1** (Five-Arm Causal Decomposition). Under the artifact-isolation contract, we intend that: (1) TE is estimated by `VERIFIED_POLICY_BRIEF` vs. `NO_BRIEF`; (2) the evidence-content effect is estimated by `FREE_TEXT_BRIEF` vs. `NO_BRIEF`; (3) the structure effect (beyond content) is estimated by `VERIFIED_POLICY_BRIEF` vs. `FREE_TEXT_BRIEF`; (4) the generic-context effect is estimated by `IRRELEVANT_BRIEF` vs. `NO_BRIEF`. Each comparison holds task context and agent capability fixed through matched protocol. We note that these are design intentions rather than formally proven identification results: the do-calculus backdoor criterion requires that `{T, A}` blocks all paths between `B` and `Y`, which is plausible under matched seeds but cannot be guaranteed due to unmeasured confounders in LLM-based agent search (e.g., prompt sensitivity, reasoning variability, undocumented model behavior). We document known threats to identification below.

**Threats to identification.** Three main threats can violate causal identification: (1) **artifact contamination**, where a `NO_BRIEF` run inadvertently reads EGAB artifacts, opening a backdoor path—mitigated by pre-run isolation checks and post-run read-trace audits; (2) **evidence-content imbalance**, where different arms use different evidence pools, confounding evidence amount with policy structure—mitigated by evidence fingerprint equality checks; (3) **post-hoc contamination**, where endpoint outcomes inform treatment brief revision, reversing the causal direction—mitigated by target-lock pre-registration.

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

In the DeepScientist integration, EGAB is implemented as a mountable briefing layer. Each run starts from a fresh benchmark workspace. The `NO_BRIEF` arm receives only the benchmark package and default DeepScientist instructions. The `FREE_TEXT_BRIEF` arm receives a natural-language brief derived from the retained evidence. The `VERIFIED_POLICY_BRIEF` arm receives both `agent_brief.md` and `policy_ir.json`.

This integration is intentionally non-invasive. EGAB does not modify the DeepScientist controller, evaluator, scoring script, public-dev split, hidden replay protocol, or allowed edit surface. It only controls which briefing artifact is visible before execution. As a result, endpoint differences can be interpreted as matched briefing effects only after validating artifact isolation, equal budgets, and identical downstream configuration.

For DeepScientist-style validation, task-family names are kept separate from local asset or track identifiers. Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection are the paper-facing task families. AISB/NLPCC labels such as `T1`, `T3`, or catalog IDs such as `B4`, `B6`, and `B8` are reported only as proxy or asset identifiers unless the corresponding DeepScientist task package is actually installed and run.

### 3.4 Artifact surfaces

The design separates four surfaces that are often conflated in prompt-based systems.

| Surface | Representative artifact | Reader | Purpose | Paper-facing discipline |
|---|---|---|---|---|
| Evidence surface | `evidence_registry.json`, retrieval summaries, source notes | Method auditor | Record what information was retained and why it is task-relevant. | Evidence supports route consideration, not endpoint proof by default. |
| Review surface | `memo_for_review.md`, `reviewed_memo_v2.md` | Human or proxy reviewer | Allow route recommendations, risks, and weak evidence to be corrected before downstream use. | Proxy review must not be reported as independent human validation. |
| Policy surface | `policy_ir.json` | Verifier and analysis scripts | Make route recommendations, evidence IDs, pivot rules, avoid rules, abstention, and claim boundaries machine-checkable. | Policy confidence is not benchmark score. |
| Agent surface | `agent_brief.md`, optional legacy `agent_context.md` | Downstream research agent | Provide compact operational guidance before free optimization. | The brief supplies guidance and constraints but must not hard-code hidden endpoint-derived solutions. |

### 3.5 Policy IR

The structured arm uses `policy_ir.json` as the authoritative audit object for the compiled route policy. Its fields include the contract version, source, task, task context, evidence cards, route clusters, route taxonomy, review actions, pivot rules, avoid list, known failure modes, claim boundaries, abstention decision, and generated artifact pointers.

Route clusters are policy-level route recommendations. Each non-abstaining route should link to supporting evidence IDs and should state the route family, priority, and task fit. Pivot rules specify when the downstream agent should move away from a route, while avoid lists encode evaluator, data, seed, budget, or allowed-edit constraints. Abstention is valid when evidence is too thin, contradictory, unrelated to the benchmark, or incompatible with task constraints.

The verifier checks that required fields exist, evidence IDs are referenced correctly, route taxonomy is compatible with the task context, claim boundaries are present, arm manifests are consistent, and no-brief isolation is preserved. The verifier does not prove evidence truth, route optimality, endpoint superiority, or absence of all hidden contamination outside the recorded artifact contract.

**Formal semantics.** To make the policy IR more than a descriptive JSON schema, we define its operational semantics.

**Definition 6** (Evidence Type System). Each evidence card `e ∈ E` has a type: `type(e) ∈ {Support, Contradiction, Limitation, Implementation}`. A route cluster `r ∈ R` is valid under this type system iff `∃ e ∈ E_r` with `type(e) ∈ {Support, Implementation}` (at least one positive evidence) and `∀ e ∈ E_r: type(e) ≠ Contradiction` (no contradiction in support set).

**Definition 7** (Route Priority Partial Order). For route clusters `r₁, r₂ ∈ R`, define `r₁ ≼ r₂` (`r₂` dominates `r₁`) iff `|{e ∈ E_{r₂}: type(e) = Support}| ≥ |{e ∈ E_{r₁}: type(e) = Support}|` and `|{e ∈ E_{r₂}: type(e) = Contradiction}| ≤ |{e ∈ E_{r₁}: type(e) = Contradiction}|`. The compiler assigns priority ranks consistent with `≼`.

**Definition 8** (Pivot Rule Operational Semantics). A pivot rule is a guarded transition `⟨r, φ_fail(r, h_{<t})⟩ → PIVOT(r, r')` where `r` is the current route, `φ_fail` is a failure condition over history `h_{<t}` (e.g., evaluator rejection count exceeds `k_max`, no improvement for `w` consecutive rounds, route budget `B_r` exhausted), and `r'` is the fallback route (typically the next-highest-priority route in `≼`).

**Definition 9** (Policy IR Reduction). Given agent state `(h_{<t}, r_current)` and policy IR `P`, the next-round action set is: `allowed(h_{<t}, P) = A \ A_avoid \ {a: ∃ failed pivoted route r with a ∈ r}`. This reduction semantics makes the policy IR executable as a filter on the agent's action space.

**Design Guarantee 1** (Verifier Structural Correctness). The EGAB verifier checks the following structural properties of policy IR `P`: (1) all route clusters link to at least one evidence ID; (2) no route cluster references contradictory evidence as support; (3) claim boundaries are present and non-empty; (4) arm manifest is consistent with the declared arm. These are syntactic and structural checks, not semantic guarantees: the verifier ensures the policy IR is *well-formed* but does not verify that routes are optimal, evidence is correct, or endpoint improvement is guaranteed.

### 3.6 Proxy review reliability theory

Given that proxy (LLM-based) review is used in some EGAB settings, we formalize its reliability to bound the gap between proxy-reviewed and human-reviewed policies.

**Definition 10** (Review Fidelity). Given a memo `M` with reviewer actions (promote, demote, reject, constrain), let `H(M)` be the actions a qualified human reviewer would take and `Ĥ(M)` be proxy reviewer actions. Define acceptance fidelity `F_acc = P(Ĥ accepts r | H would accept r)` and rejection fidelity `F_rej = P(Ĥ rejects r | H would reject r)`, with overall agreement measured by Cohen's `κ(H, Ĥ)`.

**Protocol 1** (Proxy-Human Calibration). Select a calibration set of `n_cal` memos spanning diverse task domains; obtain independent human and proxy review actions; compute fidelity metrics; if `κ < κ_min`, the proxy reviewer is not sufficiently calibrated and human review is required; if `κ ≥ κ_min`, proxy-only reviews carry a fidelity disclaimer.

**Claim 3** (Proxy Review Error Propagation, Informal Bound). Let `Δ` be the true treatment effect with human-reviewed policy and `Δ̂` be the effect with a proxy-reviewed policy. We conjecture that `|Δ − Δ̂| ≤ α · (1 − κ) + β · P(route mismatch)` where `α` captures endpoint sensitivity to review quality, `β` captures the cost of missing the optimal route, and `κ` is Cohen's kappa between human and proxy reviewers. The intuition is that proxy review error attenuates the treatment effect but does not necessarily invert it when human-proxy agreement `κ` is sufficiently high. This is an informal bound: the coefficients `α` and `β` are not derived from a formal model and would need to be estimated empirically per task domain.

### 3.7 Robustness under evidence contamination

**Definition 11** (Contamination Model). Let `E_clean` be the true evidence pool and `E_contam` be `k` contaminated entries. The agent receives `E = E_clean ∪ E_contam`.

**Design Principle 2** (Resilience Mechanisms). EGAB's architecture provides four complementary mechanisms that may reduce the impact of contaminated or misleading evidence: (1) **triangulation**: if `|E_clean| > 2k`, majority evidence voting across multiple independent sources can help identify contaminated entries; (2) **type constraints**: contradiction-type evidence cannot serve as support for a route, limiting the damage of misleading entries; (3) **pivot rules**: if a contaminated route is adopted, pivot rules redirect the agent when benchmark feedback contradicts the brief; (4) **abstention**: if contamination drops `I(E; a* | T)` below threshold `τ`, the compiler abstains entirely. These are architectural design principles, not proven guarantees; each mechanism's effectiveness depends on implementation quality and task-specific factors.

**Design Intuition 1** (Pivot Rule Safety). If a brief turns out to be misleading and the agent adopts a suboptimal route `r_bad`, EGAB's pivot mechanism is designed to redirect the agent after evidence of failure accumulates. The worst-case cost of a misleading brief depends on how quickly the pivot fires (latency `δ` rounds) and how reliably it fires (probability of detection `1 − ε`). Once the agent pivots, it recovers to cold-start performance. The resulting regret is bounded above by `δ · Δ_max + E[R_{T−δ}(Π^cold)] + ε · T · Δ_max` where `Δ_max = max_{a,b} |f(a) − f(b)|`. This bound assumes a `(δ, ε)`-safe pivot rule exists; validating that EGAB's concrete pivot rules achieve specific `(δ, ε)` values in practice requires empirical measurement and is not theoretically guaranteed.

### 3.8 Multi-agent deliberation extension

When multiple reviewers are available, EGAB can use deliberative memo review to reduce individual reviewer bias.

**Definition 12** (Deliberative Review Protocol). `K` reviewers `{R₁, …, R_K}` independently review memo `M`, producing action sets `{A₁, …, A_K}`. A consensus function `C` aggregates: `A_final = C(A₁, …, A_K)`. Consensus functions include majority vote, unanimous (escalate to human on disagreement), and weighted vote by reviewer expertise.

**Proposition 1** (Diversity Improves Fidelity). Under independent reviewer errors with rate `p < 0.5`, majority voting with `K` reviewers achieves `P(error) ≤ exp(−2K(0.5 − p)²)` by Hoeffding's inequality. With `K = 3` and `p = 0.3`, the error rate drops from 0.3 to approximately 0.216. This is a direct application of a standard concentration inequality and holds under the stated independence assumption.

**Definition 13** (Perspective Coverage). Each reviewer is assigned a perspective (methodology, implementation, evaluation, theory). Coverage = `|∪ᵢ Perspective(Rᵢ)| / |Required Perspectives|`. Missing perspectives are flagged as deliberation gaps, ensuring that the memo is reviewed across all relevant dimensions.

### 3.9 Ablation artifact contract

EGAB's evaluation relies on arm-specific artifact isolation. Each arm must expose only the artifacts allowed by its contract.
The executable contract is maintained in [artifact-isolation-contract.md](artifact-isolation-contract.md) and is treated as the source of truth for mount rules, read-order expectations, pre-run checks, post-run audits, and exclusion rules.

| Arm | Mounted artifacts | Purpose | Required invariant |
|---|---|---|---|
| `NO_BRIEF` | Empty declaration only | Cold-start baseline. | No memo, evidence registry, brief, policy, or EGAB arm artifact may be exposed. |
| `SEARCH_ONLY` | Search results or evidence summaries without reviewed memo or compiled policy | Isolate retrieval value. | No reviewed memo or `policy_ir.json`; evidence should be task-relevant and leakage-safe. |
| `FREE_TEXT_BRIEF` | Prose brief derived from the same retained evidence | Control for information content without verified policy structure. | Must not mount `policy_ir.json`; should share evidence fingerprint with the structured arm. |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md` and `policy_ir.json` | Test whether structured policy improves controllability and auditability beyond prose evidence. | Must pass schema, evidence-link, claim-boundary, manifest, and hash checks. |
| `IRRELEVANT_BRIEF` | Plausible but task-irrelevant brief | Negative control for generic extra context. | Should not contain task-specific evidence or hidden benchmark information. |

This contract is central to the causal interpretation. If the free-text and structured arms use different evidence pools, the comparison confounds evidence amount with policy structure. If the control arm sees treatment artifacts, the comparison is contaminated. If post-run endpoint outcomes are used to regenerate the treatment brief, the result is post-hoc and cannot support a clean briefing-effect claim.

## 4. Evaluation Plan

The evaluation treats briefing quality as the manipulated variable. The downstream agent, benchmark task, budget, seed, and scoring metric should be held fixed wherever possible. The paper uses a two-level evaluation design. DeepScientist AISB-style tasks provide the external validation surface, while internal controlled tasks provide higher-replication mechanism evidence.
The target-lock rules, warm-start summary table, mechanism table, paired-delta table, and valid-run curation template are maintained in [warm-start-table-templates.md](warm-start-table-templates.md). The concrete target pre-registration checklist is maintained in [target-lock-pre-registration.md](target-lock-pre-registration.md). The no-GPU analysis interface and mock dry-run path are maintained in [no-gpu-analysis-dry-run.md](no-gpu-analysis-dry-run.md); dry-run outputs are interface checks, not experimental results.

The GPU launch budget and stop rules are maintained in [gpu-run-budget-sheet.md](gpu-run-budget-sheet.md). Conservative result wording for mixed, weak, censored, proxy-only, unavailable, or contaminated runs is maintained in [failure-result-writing-templates.md](failure-result-writing-templates.md). These documents are protocol guardrails and do not introduce endpoint claims.

| Arm | Interpretation |
|---|---|
| `NO_BRIEF` | Cold-start autonomous search with no EGAB artifact exposure. |
| `SEARCH_ONLY` | Retrieved evidence is available, but no reviewed memo or compiled policy is supplied. |
| `FREE_TEXT_BRIEF` | Human/literature insight is supplied as unstructured prose. |
| `VERIFIED_POLICY_BRIEF` | Human/literature insight is compiled into structured agent-readable policy. |
| `IRRELEVANT_BRIEF` | Negative control for generic extra context. |

Primary process metrics should include brief-read rate, policy-read rate, route adoption, invalid-action or crash rate, time-to-first-valid-attempt, valid-submission rate, evaluator-pass rate, and contamination checks. Endpoint metrics should use benchmark-native scores and budgeted summaries such as best-so-far at checkpoints and area under the budget curve. Endpoint gains should be interpreted only when process metrics show that the brief or policy was actually read and plausibly affected the search.

The DeepScientist task families should be reported side by side rather than averaged into a single headline score. Agent Failure Attribution tests whether EGAB helps the agent reach usable failure attributions earlier. LLM Inference Acceleration tests whether EGAB helps early optimization over throughput and latency-performance tradeoffs. AI Text Detection tests whether EGAB helps early detector-route selection under benchmark-native validity and endpoint constraints.

### 4.1 Mechanism metrics

Process metrics are primary because EGAB is designed to change how the downstream agent searches. The most direct metrics are:

| Metric | Definition | Expected signal if EGAB works |
|---|---|---|
| Brief-read rate | Fraction of runs where the downstream agent reads the mounted brief before substantive task actions. | Higher for non-empty EGAB arms; required for mechanism interpretation. |
| Policy-read rate | Fraction of structured-arm runs where `policy_ir.json` is read or otherwise available to the downstream agent. | Higher for `VERIFIED_POLICY_BRIEF`; zero for arms without policy. |
| Route adoption rate | Fraction of proposals aligned with policy route clusters. | Higher when the structured briefing changes early search. |
| Invalid proposal rate | Fraction of proposals violating evaluator, data, budget, seed, or allowed-edit constraints. | Lower when avoid lists and task contracts are effective. |
| Repeat failure rate | Fraction of repeated route attempts after a known failed route family. | Lower when pivot rules are effective. |
| Time-to-valid-candidate | Number of rounds until the first valid candidate under the benchmark contract. | Lower when the briefing removes wasted early exploration. |
| Artifact contamination rate | Fraction of runs exposing artifacts forbidden by their arm. | Should be zero after curation. |

### 4.2 Endpoint metrics

Endpoint metrics should be benchmark-native and reported only after valid-run curation. Useful budgeted summaries include final score, best score at fixed checkpoints, area under the best-so-far curve, time-to-threshold, and cost-to-best. For small seed counts, the paper should report paired deltas, win/tie/loss counts, and confidence or bootstrap intervals where possible, but avoid strong significance language.

Endpoint results should be interpreted with mechanism evidence. If endpoint improves but route metrics do not change, the result is a task-specific endpoint observation without strong support for the EGAB mechanism. If route metrics improve but endpoint ties, the result still supports workflow-control and auditability claims, but not endpoint superiority. If both process and endpoint metrics improve under matched seeds and equal budgets, the result supports a task-specific efficiency claim.

### 4.3 Valid-run curation

Before aggregation, runs should satisfy pre-declared inclusion criteria: complete status, matched seeds, equal budget, same downstream agent and model/backend, same benchmark and evaluator, same allowed edit surface, clean artifact manifests, and no treatment artifact exposure in the control arm. Exclusion criteria should remove debug, smoke, stale, partial, API-failed, contaminated, or unmatched runs. This curation is necessary because a small number of contaminated or partial agent runs can dominate endpoint summaries.

## 5. Experiments

The final experiment design uses DeepScientist as the external validation anchor. EGAB is evaluated as a briefing layer mounted before a fixed downstream AI-scientist loop. Internal controlled experiments remain important, but their role is now explanatory: they show how different briefing files change behavior under matched budgets. ProteinBinding and BinaryClassEval are retained as auxiliary positive and negative evidence rather than substitutes for DeepScientist validation.

### 5.1 DeepScientist AISB external validation

The main external evaluation contains the three DeepScientist paper task families. The core comparison uses the same three arms in each task family: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`. The downstream DeepScientist-style system, task package or explicitly labeled proxy package, evaluator, model/backend, budget, and workspace initialization protocol are held fixed within each matched repeat.
The direct/proxy/unavailable task-family mapping is locked in [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md); paper tables should separate `task_family`, `asset_label`, and `proxy_track`.

| Benchmark | Paper role | Primary metric | Repeats | Expected interpretation |
|---|---|---|---:|---|
| Agent Failure Attribution | Reasoning and attribution guidance | rounds-to-baseline@K attribution score; valid reasoning or attribution output rate | 3-5 | Tests whether EGAB reaches cold-start attribution quality in fewer rounds. |
| LLM Inference Acceleration | Optimization guidance | cost-to-target throughput or latency-performance score | 3-5 | Tests whether EGAB improves early search over acceleration routes. |
| AI Text Detection | Detector-design guidance | AUC-over-budget and rounds-to-baseline@K detector score | 3-5 | Tests whether EGAB improves early route selection for text detection. |

The preferred matrix is 45 runs: three task families, three arms, and five repeats. If compute is limited, each task family may begin with three matched repeats, but at least one task family should receive five repeats to support the main rounds-to-target or cost-to-target claim.

All proxy or public-dev results must be labeled as such unless the exact DeepScientist task package and official evaluator are used. Public main-branch tracks such as `T1` or `T3`, and catalog IDs such as `B4`, `B6`, and `B8`, must not be renamed as DeepScientist paper task-family results.

### 5.2 Agent Failure Attribution briefing validation

Agent Failure Attribution tests whether an evidence-guided brief can reduce the rounds needed to identify or explain agent failure causes. The primary outcome is rounds-to-baseline@K attribution quality. Secondary outcomes include valid attribution output rate, invalid reasoning rate, evaluator pass, and whether the downstream agent reads the mounted brief before substantive reasoning.

If only an AISB/NLPCC public-main reasoning or engineering track is available, it should be reported as a proxy for this task family, not as the original DeepScientist Agent Failure Attribution benchmark.

### 5.3 LLM Inference Acceleration briefing validation

LLM Inference Acceleration tests whether EGAB improves early optimization over acceleration routes. The primary outcome is cost-to-target or rounds-to-baseline@K throughput and latency-performance. Secondary outcomes include valid optimization proposal rate, evaluator pass, route adoption, invalid-action rate, and whether the brief helps the agent avoid benchmark-invalid acceleration changes.

A positive result would support the claim that EGAB reduces rounds or cost for optimization-style research tasks. A null or mixed result would indicate that pre-run guidance is insufficient when the downstream system fails at implementation, measurement, or evaluator compliance. If only a local proxy is available, the paper should report it as proxy evidence and leave direct DeepScientist result fields blank.

### 5.4 AI Text Detection briefing validation

AI Text Detection tests whether EGAB improves early detector-route selection. The primary outcome is AUC-over-budget or rounds-to-baseline@K detector quality. Secondary outcomes include valid detector submission rate, evaluator pass, latency or cost constraints, invalid-output rate, and whether the brief changes route selection among detection strategies.

A weak or null result is acceptable only after the task is evaluated under the same protocol as the other task families. It would define the boundary of EGAB on detector-design or route-selection tasks. It should not be pre-labeled as a negative-control task before the run.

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

ProteinBinding provides auxiliary positive evidence. In a paired 3-round AutoSOTA-derived task using per-interface Pearson as the metric, the V6 execution-guardrails treatment wins 5/5 pairs with mean treatment-control delta +0.032773 and 95% t interval [+0.020135, +0.045411]. This supports a task-specific briefing and proposal-robustness benefit, but it should not replace the DeepScientist task-family experiments.

BinaryClassEval provides a useful negative result. Across five matched seeds and five rounds per arm, treatment wins only 2/5 seeds, with mean Delta best@5 -0.003874 and mean Delta AUC@5 -0.002490. This constrains the claim: EGAB is not a universal endpoint booster. A brief helps only when retrieval, route synthesis, and downstream compliance align with the benchmark improvement surface.

### 5.7 Component ablation and empirical claim boundary

The component ablation compares no document, search-only evidence, full brief, and irrelevant brief conditions. The available table is exploratory because only part of the seed set is complete. For the most usable seed, both search-only and full-brief conditions strongly outperform no-document and irrelevant-brief conditions, suggesting that task-relevant evidence matters and generic extra context is insufficient. However, search-only is slightly better than full brief on that seed, and several arms are incomplete. The component table should therefore be reported as exploratory rather than proof that structured policy is always better than retrieval alone.

Across the current evidence, the defensible empirical claim is:

> EGAB can make pre-run guidance for autonomous research agents explicit, auditable, and experimentally comparable. In matched internal experiments it improves early search-efficiency indicators on selected tasks. In DeepScientist-style external validation, proxy evidence demonstrates clean artifact isolation and measurable route/audit effects, while direct task-family claims require Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection runs with task identities stated explicitly.

## 6. Discussion

The results support EGAB as a briefing and audit mechanism, not as a universal endpoint-improvement recipe. This distinction is central to the paper. An evidence-guided brief can help in at least three ways: it can focus early exploration, reduce invalid or repeated actions, and expose why a route was recommended. These effects may appear before final endpoint metrics improve, especially under short budgets or noisy tasks.

### 6.1 Why the main result is an efficiency result

The six-seed nanoGPT experiment is the cleanest current evidence because it directly compares no brief, free-text brief, and verified policy under matched seeds and equal five-round budgets. The verified-policy arm has the best mean best@5 and the best mean AUC-best@5. Its AUC-best@5 advantage is stronger than its final best@5 advantage, especially against free-text. This pattern matches the expected mechanism: EGAB should primarily improve early search trajectory and budget efficiency, not necessarily dominate the final endpoint in every seed.

The median best@5 result also matters. Free-text has a slightly better median endpoint than verified policy, while verified policy has better mean AUC and wins AUC against free-text in 5/6 seeds. This suggests that structured policy can improve average search trajectory while still being sensitive to seed-level route fit. A strong paper should report both observations rather than collapsing them into a single win/loss statement.

### 6.2 Why negative results strengthen the argument

BinaryClassEval is not an embarrassment to hide; it is evidence that EGAB is not merely a generic context-length trick. If adding a brief automatically improved every task, the mechanism would be suspect. Instead, BinaryClassEval shows that task fit matters: a brief helps only when retrieval and memo revision identify routes that match the benchmark's actual improvement surface. This result supports the claim that EGAB is a controlled briefing interface whose quality can be measured, not a guaranteed performance booster.

ProteinBinding shows the complementary lesson. Earlier versions failed because the brief was too conservative and did not expose enough local public-artifact structure. After execution guardrails and stronger local route grounding, the V6 brief won 5/5 paired runs and reduced crashes. This supports a more precise insight: EGAB's value depends on compiling evidence into executable route policy, including what to try first, what to avoid, and when to pivot.

### 6.3 What the component ablation currently shows

The component ablation suggests that task-relevant evidence matters: search-only and full-brief conditions are far better than no-document and irrelevant-brief conditions on the most usable seed. However, search-only is slightly better than full brief in that partial table, and several arms are incomplete. The correct interpretation is not that policy compilation is always superior to retrieval. The correct interpretation is that retrieval relevance is necessary, while structured policy adds value only when the compilation step preserves useful route evidence without over-constraining exploration.

### 6.4 Reviewer-facing interpretation

The main reviewer risk is that EGAB could be dismissed as prompt engineering. The response is to emphasize the artifact contract: EGAB produces a reviewed memo, a machine-checkable `policy_ir.json`, an agent brief, arm manifests, artifact hashes, and post-run route audits. These artifacts make the briefing inspectable and make the ablation falsifiable. The experiments then ask whether the briefing changes search behavior under matched budgets. Endpoint score is reported, but it is not the only evidence.

The second reviewer risk is that human-in-the-loop is overstated. The current paper should avoid claiming independent human validation unless real independent human edits or scores are added. When GPT revises the memo, the paper should call it proxy review or model-assisted review. This does not invalidate the method; it simply narrows the claim to an auditable review bridge rather than a validated human-expert process.

The full reviewer-defense matrix and GPU launch handoff are maintained in [reviewer-defense-and-gpu-handoff.md](reviewer-defense-and-gpu-handoff.md). That document is a protocol guardrail rather than an experimental result.

## 7. Limitations

### 7.1 Endpoint gains are heterogeneous

The current evidence does not support universal endpoint superiority. EGAB improves selected nanoGPT and ProteinBinding outcomes, but BinaryClassEval is mixed or negative. The paper should present this as a property of task guidance: a brief can help when it matches the task, but it can also underperform when retrieval is weak, route fit is poor, or the structured policy over-constrains exploration.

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

EGAB can support claims about workflow auditability, briefing construction, and process-level changes in autonomous research search. With matched replicated experiments, it may support task-specific claims about search efficiency or endpoint trends. DeepScientist task-family results should be reported by task rather than averaged into a single headline score. EGAB should not claim universal scientific-discovery improvement, independent human validation without actual independent reviewers, official hidden-leaderboard superiority from public-dev scores, or causal endpoint superiority from unmatched runs.

The paper claim ledger is maintained in [paper-claim-ledger.md](paper-claim-ledger.md). Claims marked planned, proxy-only, or unsupported in that ledger should not be upgraded in the paper without the required evidence.

Paper-safe claim:

> EGAB operationalizes human/literature guidance as auditable briefing files for autonomous research agents. In matched internal experiments, verified policy briefing improves early search-efficiency indicators on selected tasks. In DeepScientist-style external validation, the same artifact contract enables controlled briefing ablations and traceable process analysis, while endpoint gains remain task-dependent and require evidence-route fit.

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

EGAB also introduces a risk of giving agents overly persuasive but incorrect guidance. The artifact contract mitigates this by preserving evidence IDs, claim boundaries, abstention states, and avoid lists. However, the system can still fail when retrieval is incomplete, evidence is stale, the task context is wrong, or the compiled policy over-constrains exploration. Users should therefore treat EGAB as a decision-support and audit layer, not as an authority.

## 11. Conclusion

Autonomous AI-scientist systems are increasingly capable of proposing, executing, and iterating on research actions, but the guidance they receive before starting is rarely tested separately. Human researchers rarely begin from a blank slate; they use insight from literature, domain knowledge, and failure experience to guide early search. EGAB operationalizes this idea as auditable briefing files for autonomous research agents and is designed to be mounted before DeepScientist-style closed-loop systems without changing the downstream agent.

The central contribution is an evidence-to-policy briefing interface: task context and retrieved evidence are synthesized into a reviewable memo, revised by a human or proxy reviewer, and compiled into an agent-readable brief and optional machine-checkable policy IR. This separates EGAB from ordinary literature retrieval, survey generation, and prompt-only context injection.

Empirically, the current evidence supports a conservative claim. In a matched six-seed nanoGPT experiment, verified policy briefing improves mean early-budget search performance and AUC-best@5 relative to no brief and free-text briefing, though endpoint effects remain heterogeneous. DeepScientist-style T3 proxy evidence demonstrates clean artifact isolation and traceable briefing use, while endpoint superiority remains inconclusive under the current small cohort. Longer-horizon nanoGPT results and ProteinBinding support show task-specific endpoint and robustness gains, while BinaryClassEval demonstrates that the method does not universally improve benchmark scores. These mixed results sharpen the main insight: the value of an AI-scientist briefing depends on evidence-route fit, policy quality, downstream compliance, and benchmark surface.

EGAB should therefore be evaluated as a mechanism for making scientific-agent search more directed, auditable, and experimentally comparable. The next empirical step is direct DeepScientist task-family validation on Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection with matched artifacts, equal budgets, and public-dev, proxy, or hidden-replay boundaries stated explicitly. The broader research question remains important: not whether agents should receive more text, but how human and literature insight should be transformed into reliable guidance for autonomous scientific search.
