# Paper-Ready Related Work: Human Insight Priors for AI Scientists

This file is a compressed, paper-facing version of the broader inventory in `docs/ai-scientist-related-work-inventory.md`. It is written for the advisor-aligned framing: **AI-scientist systems perform budgeted sequential research search, but existing work has not isolated human/literature insight as a controlled pre-run prior.**

## 1. Main Comparison Table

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

## 2. Related Work Prose Draft

### AI-scientist systems

Recent AI-scientist systems aim to automate increasingly large portions of the research loop. The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, and AutoResearchClaw automate idea generation, experiment execution, analysis, writing, review, or iterative improvement. These systems differ architecturally, but they share a common pattern: research is treated as a budgeted sequential search over candidate directions, with new experimental feedback used to decide what to try next. Human-in-the-loop systems such as Agent Laboratory, Virtual Lab, and Claw AI Lab further show that human goals and feedback can be valuable in agentic research workflows. However, these works generally embed human input inside a complete platform. They do not isolate the pre-run human or literature insight itself as a controlled variable while holding the downstream agent, task, budget, and evaluation fixed.

### Scientific co-scientists and executable benchmarks

Scientific co-scientist systems such as AI co-scientist, Coscientist, ChemCrow, BioDiscoveryAgent, SciAgents, and Robin demonstrate that literature retrieval, tool use, debate, and domain-specific execution can support hypothesis generation and scientific workflow automation. In parallel, benchmarks such as ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, CORE-Bench, and DiscoveryWorld move evaluation toward executable and verifiable research tasks. These benchmarks are important for EGAB because they make process traces, failure modes, and benchmark-native endpoint scores observable. Yet they are evaluation environments, not methods for constructing or comparing human/literature priors before agent execution.

### Ideation, literature synthesis, and optimization priors

ResearchAgent, Scideator, IdeaSynth, IRIS, and AI Idea Bench study literature-grounded research ideation and human-AI idea refinement. STORM and AutoSurvey-style systems retrieve and synthesize literature into structured reports. These systems are close to EGAB’s evidence-construction stage, but their typical output is a human-facing idea or survey rather than an auditable agent-readable prior tested in downstream autonomous experimentation. Separately, warm-start Bayesian optimization, meta-learned hyperparameter optimization, and expert-prior BO show that prior information can improve sample efficiency when evaluations are expensive. EGAB uses this as a conceptual lens, not as a literal claim that AI-scientist agents implement Bayesian optimization: if autonomous research is a sequential search process, the quality and structure of its starting prior should be experimentally testable.

## 3. Positioning Statement

EGAB studies a missing interface in current AI-scientist workflows: **how to convert human/literature insight into an auditable pre-run prior for an autonomous research agent.** Unlike full AI-scientist systems, EGAB is not itself the downstream scientist. Unlike survey systems, EGAB does not stop at literature synthesis. Unlike benchmark papers, EGAB manipulates the prior given to the same downstream agent under matched budgets. The core empirical question is whether different prior conditions—no brief, retrieval-only, free-text brief, structured policy brief, and irrelevant brief—change early search behavior, route adoption, failure rates, budget efficiency, and benchmark-native endpoint trends.

## 4. Claim Boundaries

- Supported claim: EGAB operationalizes human/literature insight as a controlled, auditable pre-run prior for autonomous research agents.
- Supported claim: The related work leaves room for a matched-prior ablation because prior quality and prior structure are not usually isolated from the rest of the agent platform.
- Supported claim: The Bayesian-optimization connection is a motivation for evaluating prior quality under expensive sequential search.
- Unsupported claim: EGAB is a complete AI scientist.
- Unsupported claim: EGAB proves universal endpoint superiority across all scientific discovery tasks.
- Unsupported claim: Current AI-scientist systems literally perform Bayesian optimization unless the specific system states that formalism.

## 5. Short Main-Text Version

Existing AI-scientist systems automate research loops through idea generation, experimentation, analysis, writing, and iterative refinement. Human-in-the-loop and co-scientist systems further show that human goals, literature, and scientific tools can improve scientific workflows. However, the human or literature-derived insight is usually embedded inside a larger agent system rather than isolated as a controlled pre-run variable. Literature-synthesis and ideation systems can generate useful human-facing reports or research ideas, while scientific-agent benchmarks provide executable evaluation environments. EGAB connects these lines: it converts human/literature insight into auditable agent-readable priors and evaluates whether the prior changes downstream autonomous search under matched tasks, seeds, budgets, and metrics.
