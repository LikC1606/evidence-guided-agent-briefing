# Contribution Direction: Human Insight Priors for AI Scientists

## 1. Advisor-Aligned Core Contribution

The paper should not be framed as “a literature-search skill.” The stronger contribution is:

> **AI-scientist systems are autonomous sequential research optimizers, but they lack a controlled mechanism for injecting a researcher’s insight as an explicit starting prior. EGAB studies how human/literature insight can be transformed into an auditable agent-readable prior that improves the directionality and efficiency of autonomous research search.**

This aligns with the advisor’s suggested first paragraph:

1. Modern **AI Scientist** systems aim to autonomously complete research: generate hypotheses, design experiments, run code, observe results, and iterate.
2. These systems share a common structure similar to **sequential optimization**: start from an initial belief or plan, try candidate routes, observe outcomes, and update the search.
3. During optimization, they use **scientific knowledge** and **existing experimental results**.
4. What has not been cleanly studied is how **human researcher insight** can be given to the system before optimization begins.
5. This insight can come from a researcher’s domain intuition, a systematic literature prior, or both.
6. The goal is not to constrain autonomy, but to make early research search more directed under limited budgets.

## 2. Refined Problem Statement

AI-scientist systems have made progress on automating research loops, but their search often starts from weakly structured or fully agent-generated directions. Under realistic compute and API budgets, early misdirection is costly. In human research, an expert rarely starts from a blank slate: they bring hypotheses, literature-derived priors, failure knowledge, and intuitions about promising mechanisms.

The missing research question is:

> **Can an autonomous research agent benefit from an explicit, auditable insight prior before it starts its own search?**

## 3. EGAB Method Abstraction

EGAB is a pre-execution prior-construction layer for research agents:

```text
human researcher insight
+ systematic literature/context synthesis
+ task constraints
→ human-readable memo
→ optional human or proxy revision
→ agent-readable brief / policy
→ autonomous downstream research search
```

The key design principle is:

> **The human provides direction, not the final solution. The agent still performs free downstream optimization.**

This avoids the weak framing that EGAB is merely “more context.” The method is instead a controlled channel for **turning insight into a research-search prior**.

## 4. Bayesian-Optimization Motivation

Use the Bayesian optimization analogy as motivation, not as a literal algorithmic claim.

Autonomous research loops resemble budgeted sequential optimization:

```text
initial prior → candidate route → experiment result → updated belief → next route
```

In Bayesian optimization and hyperparameter optimization, prior information, warm starts, meta-learned initializations, and expert priors can improve sample efficiency when evaluations are expensive. By analogy, AI-scientist systems should also benefit from a better starting prior when research iterations are costly.

Paper-safe wording:

> We do not claim that current AI-scientist systems implement Bayesian optimization exactly. Rather, we use Bayesian optimization as a conceptual lens: when search is sequential and evaluations are expensive, the quality of the initial prior can strongly affect early efficiency.

## 5. Related Work Comparison Table

Paper-ready compressed version: `docs/paper-ready-related-work.md`.

| Category / Work | Representative systems | Main objective | How knowledge enters the system | Does it study human/literature insight as a pre-run prior? | Difference from EGAB |
|---|---|---|---|---|---|
| Fully automated AI scientist | The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, AutoResearchClaw | Automate idea generation, experiments, reviews, and paper/report generation | Agent-generated ideas, search trees, task templates, literature/task context, findings memory | Mostly no. Human insight is not isolated as a controlled input variable before the run | EGAB studies the pre-execution insight channel itself and compares no-brief, search-only, prose, structured, and irrelevant-prior arms |
| Human-in-the-loop research labs | Agent Laboratory, Virtual Lab, Claw AI Lab | Let humans set goals or provide feedback while agents perform literature review, experiments, and reporting | Human ideas, feedback checkpoints, dashboards, artifact inspection | Partially related, but the human role is embedded in a full platform rather than isolated as a prior variable | EGAB formalizes a narrower memo-to-brief/policy interface and evaluates its causal effect under matched downstream agents |
| Scientific co-scientists | AI co-scientist, Robin, BioDiscoveryAgent, SciAgents, Coscientist, ChemCrow | Generate hypotheses or execute domain-specific scientific workflows | Literature retrieval, agent debate, domain tools, lab feedback, archive search | No controlled no-prior/prose/structured/irrelevant-prior ablation | EGAB is domain-general and tests whether insight priors alter downstream search behavior and budget efficiency |
| ML/code research agents | MLR-Copilot, AIDE, AlphaEvolve, DeepEvolve, CodeEvolve | Search over code, algorithms, or ML research implementations with executable evaluators | Retrieved code, evaluator feedback, evolutionary memory, internal reflections | No. Prior quality is not the manipulated variable | EGAB provides a plug-in prior-construction layer before these budgeted search loops begin |
| Scientific-agent benchmarks | ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, AIRS-Bench, CORE-Bench, DiscoveryWorld, FIRE-Bench | Evaluate agents on scientific discovery, ML engineering, reproducibility, and research-engineering tasks | Benchmark task statements, files, tools, scoring rubrics | No. They are evaluation environments rather than prior-construction methods | EGAB can be evaluated in these environments using trace metrics plus benchmark-native endpoints |
| Human-AI ideation systems | ResearchAgent, Scideator, IdeaSynth, IRIS, AI Idea Bench | Help humans or agents generate/refine research ideas | Literature-grounded idea facets, novelty checks, human feedback, MCTS expansion | Usually stops at idea quality rather than downstream autonomous experimentation | EGAB converts insight into agent-readable priors and measures downstream route adoption and sample efficiency |
| Literature-survey / research-assistant systems | STORM, AutoSurvey, AutoSurvey2, Agentic AutoSurvey | Retrieve, organize, and synthesize literature into reports or surveys | Web/paper retrieval, outline generation, citation organization, multi-stage synthesis | Mostly no. They produce human-facing documents, not executable research-search priors | EGAB converts evidence synthesis into downstream agent briefing artifacts and tests them in matched ablations |
| Retrieval-augmented agents | RAG agents, paper-search MCP, academic retrieval tools | Supply external knowledge to agents | Retrieved snippets, documents, or tool outputs at inference time | Usually no. Retrieval is context supply, not reviewed insight-prior construction | EGAB separates retrieval-only from reviewed/prose/structured-prior conditions |
| Warm-start / prior-aware BO | Warm-start BO, meta-learned HPO, BO with expert priors | Improve sample efficiency in expensive black-box optimization | Previous tasks, meta-learned priors, expert beliefs, prior means/distributions | Yes in optimization, but not in autonomous research-agent workflows | EGAB transfers the prior-quality question to textual AI-scientist search trajectories |

## 6. What the Related Work Table Should Prove

The table should support three claims:

1. **AI-scientist systems already perform autonomous sequential research loops.**
2. **Optimization literature already shows that good priors or warm starts can improve efficiency.**
3. **Existing AI-scientist work does not isolate human/literature insight as a controlled pre-run prior.**

Therefore EGAB’s novelty is not “retrieval” alone. Its novelty is:

> **A controlled insight-prior interface for autonomous research agents, with auditable conversion from human/literature insight to agent-readable policy and matched-arm evaluation.**

## 7. Claim Boundary

### Safe claims

- EGAB operationalizes human/literature insight as an auditable pre-run prior for autonomous research agents.
- EGAB separates retrieval-only, prose-brief, structured-policy, irrelevant-brief, and no-brief conditions.
- EGAB enables mechanism evaluation: whether the agent reads the brief, reads the policy, changes early actions, and follows route constraints.
- If supported by matched experiments, EGAB can claim improved early search directionality or sample efficiency.

### Claims to avoid

- EGAB proves human insight always improves scientific discovery.
- EGAB is itself a full AI Scientist.
- EGAB is literally Bayesian optimization.
- Endpoint gains alone prove the mechanism.
- More retrieved text is the main contribution.

## 8. Experiment Design Implied by This Contribution

The main experiments should be described as testing **prior quality under matched search budgets**.

### Arms

| Arm | Interpretation |
|---|---|
| `NO_BRIEF` | Cold-start autonomous search |
| `SEARCH_ONLY` | Literature retrieval without memo/policy compilation |
| `FREE_TEXT_BRIEF` | Human/literature insight as unstructured prose |
| `VERIFIED_POLICY_BRIEF` | Human/literature insight compiled into structured agent policy |
| `IRRELEVANT_BRIEF` | Negative control for generic extra context |

### Primary mechanism metrics

- `brief_read_rate`
- `policy_read_rate`
- `first_action_primary_brief_read_rate`
- early route adoption
- invalid or crashed proposal rate
- time-to-first-valid-attempt
- best-so-far by budget checkpoints
- AUC-over-rounds

### Endpoint metrics

Use benchmark-native scores, but present them as downstream outcomes. The core mechanism claim should be supported by process metrics plus budgeted endpoint trends, not endpoint alone.

## 9. Introduction Skeleton

Paragraph 1:

> AI-scientist systems aim to automate the full research loop: generating hypotheses, designing experiments, executing code, observing results, and iterating. Despite architectural differences, these systems share a common pattern: they perform budgeted sequential search over research directions, using scientific knowledge and accumulated experimental feedback to decide what to try next.

Paragraph 2:

> In human research, however, the search rarely starts from a blank slate. A researcher often begins with an insight: a conjecture from domain expertise, a synthesis of prior literature, or a belief about which mechanisms are promising. In sequential optimization, such priors and warm starts are known to affect sample efficiency when evaluations are expensive. Yet AI-scientist research has not systematically isolated this human/literature insight channel as a controllable input to the autonomous research loop.

Paragraph 3:

> We introduce EGAB, a pre-execution briefing layer that converts human/literature insight into an auditable agent-readable prior. EGAB first builds a human-readable memo from task context and evidence, allows revision, and then compiles the revised memo into a downstream agent brief and policy. The downstream agent remains autonomous, but its early search is initialized by a structured prior rather than by an unconstrained cold start.

## 10. References to Use

AI-scientist / autonomous research:

- The AI Scientist: https://arxiv.org/abs/2408.06292
- AI Scientist-v2: https://arxiv.org/abs/2504.08066
- DeepScientist: https://arxiv.org/abs/2509.26603
- AI-Researcher / Scientist-Bench: https://arxiv.org/abs/2505.18705
- Agent Laboratory: https://arxiv.org/abs/2501.04227
- AI co-scientist: https://arxiv.org/abs/2502.18864
- Virtual Lab: https://www.nature.com/articles/s41586-025-09442-9
- AutoResearchClaw: https://arxiv.org/abs/2605.20025
- Claw AI Lab: https://arxiv.org/abs/2605.22662

Benchmarks / ML research agents:

- MLE-bench: https://arxiv.org/abs/2410.07095
- MLAgentBench: https://arxiv.org/abs/2310.03302
- AIDE: https://arxiv.org/abs/2502.13138
- EXP-Bench: https://arxiv.org/abs/2505.24785
- RE-Bench: https://arxiv.org/abs/2411.15114
- PaperBench: https://arxiv.org/abs/2504.01848
- ScienceAgentBench: https://arxiv.org/abs/2410.05080

Human-AI ideation / insight construction:

- ResearchAgent: https://arxiv.org/abs/2404.07738
- Scideator: https://arxiv.org/abs/2409.14634
- IdeaSynth: https://arxiv.org/abs/2410.04025
- IRIS: https://arxiv.org/abs/2504.16728

Warm-start / prior-aware BO:

- Warm Starting Bayesian Optimization: https://arxiv.org/abs/1608.03585
- Learning to Warm-Start Bayesian Hyperparameter Optimization: https://arxiv.org/abs/1710.06219
- Bayesian Optimization with a Prior for the Optimum: https://arxiv.org/abs/2006.14608
- Incorporating Expert Priors into BO via Dynamic Mean Decay: https://openreview.net/forum?id=ylX5PWfK0v
