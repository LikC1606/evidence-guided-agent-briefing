# Related Work Search Notes for EGAB

This note records related work for positioning EGAB as **human/literature insight priors for AI-scientist systems**.

## 1. Autonomous AI Scientist Systems

| Work | Source | What it contributes | Relevance to EGAB | Difference / gap |
|---|---|---|---|---|
| The AI Scientist | https://arxiv.org/abs/2408.06292 | End-to-end autonomous scientific discovery loop including idea generation, experiment execution, paper writing, and review. | Establishes the AI-scientist framing: agents can automate research loops. | Does not isolate externally supplied human/literature insight as a controlled pre-run prior. |
| AI Scientist-v2 | https://arxiv.org/abs/2504.08066 | Workshop-level automated scientific discovery via agentic tree search. | Supports the view that AI scientists perform search over research directions. | Focuses on autonomous tree search rather than a human-revised insight prior before search. |
| DeepScientist | https://arxiv.org/abs/2509.26603 | Goal-oriented autonomous scientific discovery with long-horizon iterative optimization and findings memory. | Closest conceptual neighbor because it resembles Bayesian/sequential optimization over research attempts. | Uses scientific knowledge and accumulated findings during optimization; EGAB studies the pre-optimization insight prior channel. |
| AI co-scientist | https://arxiv.org/abs/2502.18864 | Multi-agent hypothesis generation, ranking, debate, and evolution. | Relevant to scientific hypothesis generation with LLM agents. | Does not primarily evaluate human/literature insight as a controlled input to downstream autonomous experimentation. |
| Kosmos | Search result: “Kosmos: An AI Scientist for Autonomous Discovery” | Structured world-model style autonomous discovery system linking literature search and data analysis. | Shows growing interest in autonomous discovery systems that integrate literature and analysis. | Appears to focus on autonomous discovery architecture, not matched-arm evaluation of researcher insight priors. |

## 2. ML Experimentation / Research-Agent Benchmarks

| Work | Source | What it contributes | Relevance to EGAB | Difference / gap |
|---|---|---|---|---|
| MLAgentBench | https://arxiv.org/abs/2310.03302 | Benchmark of 13 ML experimentation tasks; agents can read/write files, execute code, inspect outputs, and iterate. | Good external benchmark for EGAB because traces expose action sequences and process behavior. | Benchmark environment, not a method for injecting insight priors. |
| MLE-bench | https://arxiv.org/abs/2410.07095 | 75 Kaggle-derived ML engineering tasks with benchmark-native endpoint metrics and human leaderboard baselines. | Strong endpoint benchmark for future EGAB evaluation. | Measures agent capability and resource scaling; does not study pre-run insight priors. |
| AIDE | https://arxiv.org/abs/2502.13138 | Frames ML engineering as code-space/tree search; reuses and refines promising solutions. | Strong evidence that ML-agent research is naturally viewed as search/optimization. | Optimizes code search autonomously; EGAB is a prior-shaping layer that can be used before such search. |
| MLE-Dojo | https://arxiv.org/abs/2505.07782 | Gym-style framework for evaluating and improving autonomous LLM agents in iterative ML engineering. | Reinforces need for reproducible environments and iterative workflow metrics. | Does not specifically target human/literature insight priors. |

## 3. Literature Discovery, Survey, and Knowledge-Curation Systems

| Work | Source | What it contributes | Relevance to EGAB | Difference / gap |
|---|---|---|---|---|
| Literature-Based Discovery / Arrowsmith | Review: https://pmc.ncbi.nlm.nih.gov/articles/PMC7924697/ ; Arrowsmith: https://www.sciencedirect.com/science/article/pii/S0169260798000339 | Long tradition of using literature to generate or assess hypotheses. | Historical foundation for literature-derived scientific insight. | Usually supports hypothesis discovery/search, not downstream autonomous agent policy under matched ablation arms. |
| AutoSurvey | https://arxiv.org/abs/2406.10252 | Automated survey generation using retrieval, outline generation, drafting, integration, and evaluation. | Useful for EGAB’s retrieval/synthesis stage. | Produces literature surveys, not executable research-search priors for agents. |
| AutoSurvey2 | https://arxiv.org/abs/2510.26012 | Multi-stage retrieval-augmented survey generation with iterative refinement and multi-LLM evaluation. | Useful design inspiration for better evidence synthesis and quality control. | Still survey-oriented; EGAB compiles insight into downstream agent brief/policy and evaluates behavior changes. |
| Agentic AutoSurvey | https://arxiv.org/abs/2509.18661 | Multi-agent automated survey generation with paper search, topic mining, writing, and quality evaluation agents. | Relevant to systematic literature organization. | Does not test whether survey-derived insight improves autonomous experimentation. |
| STORM | Project: https://github.com/stanford-oval/storm | Knowledge curation and report generation via retrieval and synthesis. | Useful retrieval/knowledge-curation baseline. | Produces reports rather than agent-executable research priors. |

## 4. Warm-Start, Prior-Aware, and Expert-Prior Bayesian Optimization

| Work | Source | What it contributes | Relevance to EGAB | Difference / gap |
|---|---|---|---|---|
| Initializing Bayesian HPO via Meta-Learning | https://ojs.aaai.org/index.php/AAAI/article/view/9354 | Starts optimization from promising configurations based on similar datasets; explicitly mirrors expert strategy. | Strong conceptual support for “good starting points improve sample efficiency.” | Works on HPO configuration spaces, not open-ended research-agent trajectories. |
| Warm Starting Bayesian Optimization | https://arxiv.org/abs/1608.03585 | Framework for warm-starting BO across related optimization problems to reduce solution time. | Supports the prior/warm-start motivation. | Technical BO method; EGAB transfers the intuition to agentic research search. |
| Warmstarting Model-Based Algorithm Configuration | https://arxiv.org/abs/1709.04636 | Uses prior configuration runs to warm-start model-based algorithm configuration. | Supports reusing prior information in expensive optimization. | Prior comes from previous tasks/runs, not human/literature memo revision. |
| Learning to Warm-Start Bayesian HPO | Search result: “Learning to Warm-Start Bayesian Hyperparameter Optimization” | Learns warm-start behavior for Bayesian HPO. | Reinforces sample-efficiency benefits from learned priors. | HPO-specific; EGAB’s prior is textual/semantic and agent-readable. |
| Prior-Guided Bayesian Optimization | https://openreview.net/forum?id=4SZ9Ft--pDl | Injects expert knowledge into BO as priors over promising input regions. | Closest optimization analogy for “human insight prior.” | Uses formal priors in BO; EGAB uses reviewed memos and policies for LLM agents. |
| Dynamic Priors in BO for HPO | https://openreview.net/forum?id=vRjHAzyWr1 | Allows repeated user input/expert knowledge at runtime via prior distributions. | Supports human/expert steering during optimization. | Formal HPO setting, not autonomous scientific discovery agents. |
| Incorporating Expert Priors into BO via Dynamic Mean Decay | https://openreview.net/forum?id=ylX5PWfK0v | Incorporates expert priors into GP mean with decay to balance expert knowledge and observed data. | Strong support for the principle that expert priors can accelerate optimization while being overridden by evidence. | EGAB needs an analogous mechanism for agent search: insight guides early behavior but empirical feedback remains decisive. |

## 5. Main Positioning Claim

The related work suggests a clean gap:

1. AI-scientist systems automate research loops and increasingly use search, memory, and iterative feedback.
2. Literature and survey systems can synthesize scientific knowledge.
3. Bayesian optimization research shows that starting priors, warm starts, and expert priors can improve efficiency in expensive sequential optimization.
4. But current AI-scientist work does not cleanly evaluate **human/literature insight as a controlled pre-run prior** for autonomous research agents.

Therefore EGAB should be positioned as:

> A pre-execution insight-prior interface for AI scientists: it converts researcher/literature insight into an auditable agent-readable brief/policy, then evaluates whether this prior changes early search behavior and budget efficiency under matched arms.

## 6. Related Work Table for Paper Draft

| Line of work | Representative work | Prior / knowledge source | Uses autonomous experimentation? | Evaluates human/literature insight as controlled prior? | EGAB distinction |
|---|---|---|---:|---:|---|
| AI scientist systems | The AI Scientist, AI Scientist-v2, DeepScientist, AI co-scientist | Agent-generated hypotheses, literature/context, experiment feedback | Yes | No | EGAB isolates pre-run researcher/literature insight as an input channel |
| ML research-agent benchmarks | MLAgentBench, MLE-bench, AIDE, MLE-Dojo | Task statement, tool traces, previous solutions/search tree | Yes | No | EGAB uses these as environments to test prior-induced behavior changes |
| Literature discovery / surveys | Arrowsmith/LBD, STORM, AutoSurvey, AutoSurvey2 | Retrieved literature and citation structure | Mostly no | Partially, for hypothesis/survey quality only | EGAB compiles literature insight into executable agent policy |
| Retrieval-augmented agents | RAG, academic-search MCP/tools | Retrieved snippets/documents | Sometimes | No | EGAB separates retrieval-only from revised/structured-prior arms |
| Prior-aware optimization | warm-start BO, meta-learned HPO, expert-prior BO | Prior tasks, expert beliefs, prior distributions | No, formal optimization | Yes, in BO/HPO settings | EGAB transfers prior-quality evaluation to autonomous research-agent search |
