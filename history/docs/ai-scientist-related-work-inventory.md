# AI Scientist Related Work Inventory

This file records a broad related-work search for EGAB. Scope: AI-scientist systems, autonomous scientific discovery agents, research-agent benchmarks, human-AI scientific ideation systems, and closed-loop scientific discovery systems.

The list is intentionally broad. It should be pruned later for the final paper.

Last expanded: 2026-06-01.

Search scope used for this expansion: `"AI Scientist"`, `"autonomous scientific discovery"`, `"LLM agents scientific discovery"`, `"AI co-scientist"`, `"research agent scientific discovery"`, `"scientific discovery benchmark agents"`, `"human-AI scientific ideation"`, `"AI research agent benchmark"`, `"algorithmic discovery agent"`, and domain-specific variants for biology, chemistry, climate, cosmology, equations, mathematics, and ML research.

## 1. Inclusion Criteria

Included works satisfy at least one criterion:

1. Explicitly aim at an **AI Scientist**, autonomous scientist, robot scientist, co-scientist, or autonomous scientific discovery.
2. Automate multiple stages of the scientific workflow: literature review, hypothesis generation, experiment planning, coding, execution, analysis, or paper writing.
3. Benchmark AI agents on scientific discovery, ML experimentation, hypothesis generation, or scientific coding.
4. Provide human-AI scientific ideation or literature-grounded idea development closely related to EGAB’s insight-prior stage.

## 2. Core AI-Scientist / Autonomous Discovery Systems

| Work | Year | Link | Main idea | Relation to EGAB |
|---|---:|---|---|---|
| The AI Scientist | 2024 / Nature 2026 | https://arxiv.org/abs/2408.06292 ; https://www.nature.com/articles/s41586-026-10265-5 | End-to-end automated AI research: idea generation, code, experiments, paper writing, automated review. | Establishes the full AI-scientist framing; EGAB studies pre-run human/literature insight priors rather than full-loop replacement. |
| AI Scientist-v2 | 2025 | https://arxiv.org/abs/2504.08066 | Workshop-level automated discovery via progressive agentic tree search and experiment-manager agent. | Strong evidence that AI scientist systems are search processes; EGAB shapes the starting prior before search. |
| DeepScientist | 2025 | https://arxiv.org/abs/2509.26603 | Goal-oriented autonomous discovery over long horizons with iterative findings and frontier-pushing tasks. | Closest system for EGAB experiments; EGAB targets the missing pre-optimization insight-prior channel. |
| AI-Researcher / Scientist-Bench | 2025 | https://arxiv.org/abs/2505.18705 | Autonomous scientific innovation system plus benchmark over guided and open-ended AI research tasks. | Relevant full-loop AI-research automation and evaluation baseline. |
| Agent Laboratory | 2025 | https://arxiv.org/abs/2501.04227 ; https://agentlaboratory.github.io/ | Takes a human-produced research idea and assists through literature review, experimentation, and report writing with feedback points. | Very close HITL neighbor; EGAB differs by formalizing insight as an auditable pre-run prior and matched-arm evaluation. |
| AgentRxiv | 2025 | https://arxiv.org/abs/2503.18102 | Collaborative autonomous research through an agent-accessible preprint server where agents share and build on reports. | Related to cumulative agent science; EGAB focuses on researcher/literature insight priors for one downstream run. |
| MLR-Copilot | 2024 | https://arxiv.org/abs/2408.14033 ; https://github.com/du-nlp-lab/MLR-Copilot | Autonomous ML research with idea generation, implementation, and execution agents. | Automates ML research; EGAB can be positioned as prior shaping before such an agent starts searching. |
| ResearchAgent | 2024 | https://arxiv.org/abs/2404.07738 | Literature-grounded research idea generation with reviewing agents and iterative refinement. | Strong related work for literature-derived ideas; EGAB converts reviewed ideas into downstream executable agent policy. |
| ResearchCodeAgent | 2025 | https://arxiv.org/abs/2504.20117 | Converts research methodologies from papers into runnable code using a multi-agent system. | Automates implementation/reproduction stage; EGAB is earlier-stage prior construction and route guidance. |
| EXP-Bench | 2025 | https://arxiv.org/abs/2505.24785 | Benchmark asking agents to plan, implement, execute, and analyze AI research experiments from papers/code. | Strong external benchmark candidate for EGAB. |

## 3. Scientific Co-Scientist and Domain-Specific Discovery Systems

| Work | Year | Link | Main idea | Relation to EGAB |
|---|---:|---|---|---|
| AI co-scientist | 2025 | https://arxiv.org/abs/2502.18864 | Gemini-based multi-agent system for hypothesis generation, debate, ranking, and refinement. | Strong co-scientist baseline; EGAB focuses on controlled prior injection before downstream experimentation. |
| Robin | 2025 | https://arxiv.org/abs/2505.13400 ; https://www.futurehouse.org/research-announcements/demonstrating-end-to-end-scientific-discovery-with-robin-a-multi-agent-system | FutureHouse multi-agent system for disease hypothesis generation, candidate selection, and lab-in-the-loop validation. | Shows literature-to-experiment discovery loop; EGAB’s contribution is a general prior interface and ablation protocol. |
| Kosmos | 2025 | https://arxiv.org/abs/2511.02824 | AI scientist for autonomous discovery, addressing long-horizon coherence with world-model/memory style mechanisms. | Related long-horizon autonomous discovery; EGAB complements by improving initial direction. |
| Qiushi Discovery Engine | 2026 | https://arxiv.org/abs/2604.27092 | End-to-end autonomous discovery on a real optical platform with long-horizon LLM-mediated actions. | Physical-system AI scientist evidence; EGAB is computational/pre-run prior layer. |
| cmbagent | 2025 | https://arxiv.org/abs/2507.07257 | Open-source planning and control multi-agent system for cosmology research tasks with no human in the loop. | Related scientific task automation; EGAB studies human/literature insight rather than removing humans. |
| Virtual Lab | 2025 | https://www.nature.com/articles/s41586-025-09442-9 ; https://github.com/zou-group/virtual-lab | LLM-agent team designs SARS-CoV-2 nanobodies; human sets agenda and performs experimental validation. | Very relevant HITL scientific-agent system; EGAB differs by evaluating insight prior as an arm in downstream agent experiments. |
| MIND | 2026 | https://arxiv.org/abs/2604.13699 | AI co-scientist for materials research with hypothesis refinement, experimentation, and debate-based validation. | Domain-specific co-scientist; EGAB is domain-general prior construction. |
| DiscoVerse | 2025 | https://arxiv.org/abs/2511.18259 | Multi-agent pharmaceutical co-scientist for traceable drug discovery and reverse translation over large archives. | Related source-linked synthesis and decision support; EGAB targets experimental-search steering. |
| Coscientist | 2023 | https://www.nature.com/articles/s41586-023-06792-0 | LLM-based autonomous chemical research agent capable of planning and performing chemistry experiments. | Earlier physical-world autonomous science agent; EGAB focuses on research insight priors and agent behavior metrics. |
| ChemCrow | 2023/2024 | https://arxiv.org/abs/2304.05376 ; https://www.nature.com/articles/s42256-024-00832-8 | Chemistry LLM agent augmented with domain tools for synthesis, drug discovery, and materials design. | Tool-augmented scientific agent; EGAB can use similar agents as downstream systems. |
| Genesis / Adam / Eve robot scientists | 2009–2024 | https://pubmed.ncbi.nlm.nih.gov/20119518/ ; https://arxiv.org/abs/2408.10689 | Classical closed-loop robot scientists for biology/drug discovery and next-generation systems biology automation. | Historical foundation for closed-loop AI scientist; EGAB focuses on LLM-agent-era prior injection. |

## 4. Benchmarks for AI Scientist / Scientific Agents

| Benchmark | Link | What it evaluates | Relevance to EGAB |
|---|---|---|---|
| ScienceAgentBench | https://arxiv.org/abs/2410.05080 ; https://github.com/OSU-NLP-Group/ScienceAgentBench | Language agents on data-driven scientific discovery tasks from peer-reviewed publications. | Strong external benchmark for process and endpoint evaluation. |
| MLAgentBench | https://arxiv.org/abs/2310.03302 | ML experimentation agents on tasks requiring file/code/experiment iteration. | Already integrated into EGAB pilots; useful for trace-level process metrics. |
| MLE-bench | https://arxiv.org/abs/2410.07095 | ML engineering agents on Kaggle-derived tasks with objective endpoint metrics. | Strong endpoint benchmark for future EGAB evaluation. |
| EXP-Bench | https://arxiv.org/abs/2505.24785 | AI research experiment planning, implementation, execution, and analysis. | Directly aligned with autonomous AI research. |
| BioKGBench | https://arxiv.org/abs/2407.00466 | Biomedical agent literature understanding and knowledge-graph checking. | Good for scientific grounding/retrieval ability. |
| HypoBench | https://arxiv.org/abs/2504.11524 | Systematic benchmark for hypothesis generation across real and synthetic tasks. | Relevant to idea/hypothesis prior quality. |
| AI Idea Bench 2025 | https://arxiv.org/abs/2504.14191 | Evaluation of AI research idea generation over 3,495 AI papers. | Useful for evaluating insight generation, but not downstream autonomous experimentation. |
| MLE-Dojo | https://arxiv.org/abs/2505.07782 | Gym-style environment for autonomous LLM agents in iterative ML engineering. | Potential future downstream environment. |
| D3-Gym | https://arxiv.org/abs/2604.27977 | Verifiable environments for real-world scientific data-driven discovery. | Future benchmark candidate for training/evaluation. |

## 5. Human-AI Scientific Ideation and Insight Construction

| Work | Link | Main idea | Relation to EGAB |
|---|---|---|---|
| Scideator | https://arxiv.org/abs/2409.14634 | Human-LLM scientific idea generation via paper-facet extraction/recombination and novelty checking. | Very close to EGAB’s insight-construction stage; EGAB then compiles insight into agent-executable policy. |
| IdeaSynth | https://arxiv.org/abs/2410.04025 | Iterative research idea development with literature-grounded feedback over idea facets. | Supports memo/brief refinement design. |
| IRIS | https://arxiv.org/abs/2504.16728 | Interactive research ideation system with HITL feedback, MCTS expansion, and literature synthesis. | Strong HITL ideation neighbor; EGAB differs by testing downstream search behavior. |
| ResearchAgent | https://arxiv.org/abs/2404.07738 | Literature-connected idea generation and reviewing agents. | Literature prior construction baseline. |
| AI co-scientist | https://arxiv.org/abs/2502.18864 | Multi-agent hypothesis generation and refinement. | Related to hypothesis ideation; EGAB treats insight as prior for another agent. |

## 6. Surveys and Positioning Papers

| Survey | Link | Use in paper |
|---|---|---|
| From Automation to Autonomy: A Survey on LLMs in Scientific Discovery | https://arxiv.org/abs/2505.13259 | Use for taxonomy: Tool → Analyst → Scientist and autonomy framing. |
| Towards Scientific Intelligence: A Survey of LLM-based Scientific Agents | https://arxiv.org/abs/2503.24047 | Use for architectures, benchmarks, and challenges of scientific agents. |
| Agentic AI for Scientific Discovery | https://arxiv.org/abs/2503.08979 | Use for broader agentic AI-for-science landscape. |
| Automated Scientific Discovery: From Equation Discovery to Autonomous Discovery Systems | https://link.springer.com/article/10.1007/s10994-025-06955-2 | Use for historical framing from equation discovery to autonomous systems and intervention/hints gap. |
| A Process-Centric Survey of AI for Scientific Discovery / EXHYTE | https://pmc.ncbi.nlm.nih.gov/articles/PMC12776506/ | Use for process-centric framing: Explore, Hypothesize, Test. |
| From AI for Science to Agentic Science | https://agenticscience.github.io/ | Use for “agentic science” terminology and taxonomy. |
| Scaling Laws of Scientific Discovery with AI and Robot Scientists | https://arxiv.org/abs/2503.22444 | Use for macro framing of autonomous generalist scientist systems. |

## 7. Optimization / Prior Literature Supporting the Advisor’s BO Analogy

These are not AI-scientist systems, but they support the claim that a good starting prior can improve sample efficiency in expensive sequential optimization.

| Work | Link | Use |
|---|---|---|
| Initializing Bayesian HPO via Meta-Learning | https://ojs.aaai.org/index.php/AAAI/article/view/9354 | Evidence that starting from promising prior configurations accelerates HPO. |
| Warm Starting Bayesian Optimization | https://arxiv.org/abs/1608.03585 | General warm-start BO framing. |
| Warmstarting Model-Based Algorithm Configuration | https://arxiv.org/abs/1709.04636 | Reusing prior runs to improve expensive configuration search. |
| Prior-Guided Bayesian Optimization | https://openreview.net/forum?id=4SZ9Ft--pDl | Expert/input-region priors in BO. |
| Dynamic Priors in BO for HPO | https://openreview.net/forum?id=vRjHAzyWr1 | Runtime user/expert knowledge in HPO. |
| Expert priors via dynamic mean decay | https://openreview.net/forum?id=ylX5PWfK0v | Expert prior helps early optimization but decays as evidence accumulates; useful analogy for EGAB. |

## 8. Closest Neighbors to EGAB

| Closest neighbor | Why close | Key difference EGAB should emphasize |
|---|---|---|
| Agent Laboratory | Human provides research idea; system performs literature, experiments, report writing with feedback. | EGAB isolates and evaluates the insight prior itself with `NO_BRIEF`, `SEARCH_ONLY`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`, and `IRRELEVANT_BRIEF` arms. |
| Virtual Lab | Human agenda plus AI scientist team; strong HITL scientific discovery example. | EGAB is designed as a plug-in prior layer for arbitrary downstream agents, not a fixed multi-agent lab. |
| Scideator / IdeaSynth / IRIS | Human-LLM literature-grounded ideation and refinement. | EGAB evaluates whether the resulting insight changes downstream autonomous experimentation behavior. |
| ResearchAgent | Literature-grounded idea generation plus reviewing agents. | EGAB focuses on converting reviewed insight into policy and measuring route adoption/process metrics. |
| AI Scientist-v2 / DeepScientist | Autonomous search/optimization over research routes. | EGAB provides the pre-run insight prior before such search begins. |

## 9. Main Gap After Search

The search supports this paper gap:

> Existing AI-scientist systems automate or benchmark scientific research loops, and human-AI ideation systems help researchers form ideas. However, the field lacks a controlled, reproducible study of how a human/literature insight prior, compiled into agent-readable policy before execution, changes the search behavior and sample efficiency of autonomous research agents.

This is the current strongest contribution framing for EGAB.

## 10. Expanded AI-Scientist Corpus

This section is the broader working inventory after the additional search pass. Use it as the source list before pruning into the main paper. `Main` means likely main-text related work; `Appendix` means useful for breadth but too detailed for the main table; `Background` means cite only if needed for historical/domain context.

### 10.1 Full-Loop or Near Full-Loop AI-Scientist Systems

| Work | Year | Link | Core mechanism | Use |
|---|---:|---|---|---|
| The AI Scientist | 2024 / Nature 2026 | https://arxiv.org/abs/2408.06292 ; https://www.nature.com/articles/s41586-026-10265-5 | Generates ideas, code, experiments, figures, papers, and reviews in ML research. | Main |
| AI Scientist-v2 | 2025 | https://arxiv.org/abs/2504.08066 | Progressive agentic tree search, experiment-manager agent, template-free extension. | Main |
| DeepScientist | 2025 | https://arxiv.org/abs/2509.26603 | Goal-oriented long-horizon discovery framed as Bayesian optimization with findings memory. | Main |
| AI-Researcher / Scientist-Bench | 2025 | https://arxiv.org/abs/2505.18705 | Full research pipeline plus guided/open-ended benchmark for autonomous AI research. | Main |
| Agent Laboratory | 2025 | https://arxiv.org/abs/2501.04227 ; https://agentlaboratory.github.io/ | Human-provided idea, then literature review, experimentation, and report writing with feedback points. | Main |
| AgentRxiv | 2025 | https://arxiv.org/abs/2503.18102 | Shared preprint server for autonomous agent labs to upload/reuse reports. | Appendix |
| MLR-Copilot | 2024 | https://arxiv.org/abs/2408.14033 ; https://github.com/du-nlp-lab/MLR-Copilot | Idea generation, experiment implementation, retrieved prototype code, execution and debugging. | Main |
| ResearchCodeAgent | 2025 | https://arxiv.org/abs/2504.20117 | Converts methodology text in papers into executable code with a multi-agent system. | Appendix |
| AutoResearchClaw | 2026 | https://arxiv.org/abs/2605.20025 ; https://github.com/aiming-lab/AutoResearchClaw | Multi-agent debate, self-healing execution, verifiable reporting, HITL modes, cross-run evolution. | Main |
| Claw AI Lab | 2026 | https://arxiv.org/abs/2605.22662 ; https://clawailab.ai/ | Interactive multi-agent research lab with dashboard, artifact inspection, rollback/resume, and code harness. | Main |
| SelfAI | 2025/2026 | https://arxiv.org/abs/2512.00403 | Trajectory-driven long-horizon discovery with efficiency-diversity trade-off and adaptive stopping. | Main |
| InternAgent-1.5 | 2026 | https://arxiv.org/abs/2602.08990 | Unified generation-verification-evolution architecture for long-horizon autonomous discovery. | Appendix |
| POISE | 2026 | https://arxiv.org/abs/2603.23951 | Closed-loop discovery of LLM-RL algorithms using executable proposals, evaluations, and reflections. | Appendix |
| AutoDS / AutoDiscovery | 2025/2026 | https://arxiv.org/abs/2507.00310 ; https://www.capitalone.com/tech/publications/open-ended-scientific-discovery-via-bayesian-surprise/ | Open-ended autonomous discovery using Bayesian surprise and MCTS to choose hypotheses without fixed human-specified questions. | Main |
| CycleResearcher | 2024 | https://arxiv.org/abs/2411.00816 | Automated research and review cycle for ML papers using research/review dynamics. | Appendix |

### 10.2 Domain-Specific Scientific Discovery Agents

| Work | Year | Link | Domain / mechanism | Use |
|---|---:|---|---|---|
| AI co-scientist | 2025 / Nature 2026 | https://arxiv.org/abs/2502.18864 ; https://www.nature.com/articles/s41586-026-10644-y | Gemini multi-agent hypothesis generation, debate, ranking, and biomedical validation. | Main |
| Virtual Lab | 2025 | https://www.nature.com/articles/s41586-025-09442-9 ; https://github.com/zou-group/virtual-lab | LLM PI and scientist agents design SARS-CoV-2 nanobodies with human high-level feedback and wet-lab validation. | Main |
| Coscientist | 2023 | https://www.nature.com/articles/s41586-023-06792-0 | GPT-4-based chemical agent with search, code execution, documentation lookup, and experimental automation. | Main |
| ChemCrow | 2023/2024 | https://arxiv.org/abs/2304.05376 ; https://www.nature.com/articles/s42256-024-00832-8 | Chemistry LLM agent augmented with expert tools for synthesis, drug discovery, and materials design. | Main |
| BioDiscoveryAgent | 2024/2025 | https://arxiv.org/abs/2405.17631 ; https://github.com/snap-stanford/BioDiscoveryAgent | Closed-loop genetic perturbation experiment design with literature search, gene search, and critique. | Main |
| SciAgents | 2024 | https://arxiv.org/abs/2409.05556 | Materials discovery via ontology knowledge graphs, data retrieval, and multi-agent reasoning. | Main |
| Scientific Generative Agent | 2024 | https://arxiv.org/abs/2405.09783 | Bilevel optimization: LLM proposes scientific hypotheses and simulations provide feedback. | Appendix |
| VirSci / Virtual Scientists | 2024 | https://arxiv.org/abs/2410.09403 | Multi-agent system for collaborative scientific idea generation and refinement. | Appendix |
| AstroAgents | 2025 | https://arxiv.org/abs/2503.23170 | Multi-agent astrobiology hypothesis generation from mass spectrometry and literature. | Appendix |
| Kosmos | 2025 | https://arxiv.org/abs/2511.02824 | Data-driven discovery with literature-search agent, data-analysis agent, and shared world model. | Main |
| SR-Scientist | 2025/2026 | https://arxiv.org/abs/2510.11661 | Autonomous equation discovery agent that writes code, evaluates formulas, and optimizes with feedback. | Appendix |
| SLDAgent / Scaling-law discovery | 2025/2026 | https://arxiv.org/abs/2507.21184 | Evolution-based agent for discovering scaling-law formulas from literature-derived tasks. | Appendix |
| ClimAgent / ClimaBench | 2026 | https://arxiv.org/abs/2604.16922 | Autonomous climate-science modeling and analysis plus domain benchmark. | Appendix |
| CMBEvolve / CosmoEvolve | 2026 | https://arxiv.org/abs/2605.14791 | Cosmology code evolution and open-ended virtual research lab. | Appendix |
| AI Fluid Scientist | 2025/2026 | https://arxiv.org/abs/2512.04716 | Experimental fluid-mechanics AI scientist with hypothesis generation, robotic execution, data analysis, and manuscript preparation. | Appendix |
| Qiushi Discovery Engine | 2026 | https://arxiv.org/abs/2604.27092 | End-to-end autonomous discovery on a real optical platform. | Background |
| cmbagent | 2025 | https://arxiv.org/abs/2507.07257 | Planning and control multi-agent system for cosmology research tasks. | Background |
| MIND | 2026 | https://arxiv.org/abs/2604.13699 | Materials co-scientist with hypothesis refinement, experimentation, and debate-based validation. | Background |
| DiscoVerse | 2025 | https://arxiv.org/abs/2511.18259 | Pharmaceutical co-scientist with traceable archive-scale discovery. | Background |

### 10.3 Algorithmic / Mathematical Discovery Agents

These are not full empirical AI-scientist systems, but they are important because they strongly support the view of autonomous research as budgeted search with automated evaluation.

| Work | Year | Link | Why relevant | Use |
|---|---:|---|---|---|
| AlphaEvolve | 2025 | https://arxiv.org/abs/2506.13131 ; https://deepmind.google/blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/ | Evolutionary coding agent using LLM proposals and automated evaluators for algorithm discovery. | Main/Appendix |
| DeepEvolve | 2025 | https://arxiv.org/abs/2510.06056 | Combines deep research, external knowledge retrieval, cross-file editing, and algorithm evolution. | Appendix |
| CodeEvolve | 2025/2026 | https://arxiv.org/abs/2510.14150 | Open-source evolutionary coding agent with matched AlphaEvolve-style benchmarks. | Appendix |
| Mathematical exploration with AlphaEvolve | 2025 | https://arxiv.org/abs/2511.02864 | Uses AlphaEvolve for mathematical construction search and discovery at scale. | Background |

### 10.4 Benchmarks for Scientific Agents and AI-Research Agents

| Benchmark | Year | Link | What it evaluates | Use |
|---|---:|---|---|---|
| ScienceAgentBench | 2024/2025 | https://arxiv.org/abs/2410.05080 ; https://github.com/OSU-NLP-Group/ScienceAgentBench | Data-driven scientific discovery tasks from peer-reviewed papers; emphasizes task-level rigor before end-to-end claims. | Main |
| MLAgentBench | 2023/2024 | https://arxiv.org/abs/2310.03302 | Machine-learning experimentation agents with file/code/execution traces and interpretable plans. | Main |
| MLE-bench | 2024/2025 | https://arxiv.org/abs/2410.07095 | Kaggle-derived ML engineering tasks with leaderboard-style endpoint metrics. | Main |
| AIDE | 2025 | https://arxiv.org/abs/2502.13138 | Treats ML engineering as code-space tree search; reports resource scaling and benchmark performance. | Main |
| EXP-Bench | 2025 | https://arxiv.org/abs/2505.24785 | End-to-end AI research experiments from influential AI papers; reports very low full-execution success. | Main |
| RE-Bench | 2024/2025 | https://arxiv.org/abs/2411.15114 ; https://openreview.net/forum?id=3rB0bVU6z6 ; https://github.com/METR/RE-Bench | Seven open-ended ML research-engineering tasks with human-expert comparisons and continuous scoring. | Main |
| PaperBench | 2025 | https://arxiv.org/abs/2504.01848 ; https://openai.com/research/paperbench/ | Agents replicate ICML 2024 papers from scratch with rubric-based grading. | Main |
| AIRS-Bench | 2026 | https://arxiv.org/abs/2602.06855 | Twenty frontier AI research-science tasks spanning the full lifecycle without baseline code. | Main |
| CORE-Bench | 2024/2025 | https://arxiv.org/abs/2409.11363 | Computational reproducibility benchmark with 270 tasks from 90 scientific papers. | Main |
| DISCOVERYWORLD | 2024 | https://arxiv.org/abs/2406.06769 | Virtual environment for complete scientific discovery cycles in simulated worlds. | Main |
| MLE-Dojo | 2025 | https://arxiv.org/abs/2505.07782 | Gym-style iterative MLE environments for training/evaluating LLM agents. | Appendix |
| FIRE-Bench | 2026 | https://arxiv.org/abs/2602.02905 | Full-cycle rediscovery of scientific insights from high-impact ML papers. | Main |
| AutoResearchBench | 2026 | https://arxiv.org/abs/2604.25256 | Complex scientific literature discovery: deep target-paper search and wide collection tasks. | Main |
| BioKGBench | 2024 | https://arxiv.org/abs/2407.00466 | Biomedical literature understanding and KG checking. | Appendix |
| HypoBench | 2025/2026 | https://arxiv.org/abs/2504.11524 | Systematic hypothesis-generation evaluation over real and synthetic tasks. | Main |
| AI Idea Bench 2025 | 2025 | https://arxiv.org/abs/2504.14191 | AI research idea generation over 3,495 AI papers. | Appendix |
| D3-Gym | 2026 | https://arxiv.org/abs/2604.27977 | Verifiable environments for real-world data-driven scientific discovery. | Appendix |
| Aviary | 2024 | https://arxiv.org/abs/2412.21154 ; https://www.futurehouse.org/research-announcements/aviary | Gymnasium for language agents with scientific environments including molecular cloning, literature QA, and protein stability. | Main |

### 10.5 Human-AI Scientific Ideation and Insight Construction

| Work | Year | Link | Main idea | Use |
|---|---:|---|---|---|
| ResearchAgent | 2024/2025 | https://arxiv.org/abs/2404.07738 | Literature-grounded idea generation with reviewing agents and iterative refinement. | Main |
| Scideator | 2024/2026 | https://arxiv.org/abs/2409.14634 | Human-LLM scientific ideation via facet extraction, recombination, and novelty checking. | Main |
| IdeaSynth | 2024/2025 | https://arxiv.org/abs/2410.04025 | Literature-grounded feedback for iterative research idea development. | Main |
| IRIS | 2025 | https://arxiv.org/abs/2504.16728 | Interactive HITL ideation with MCTS expansion, fine-grained feedback, and query-based literature synthesis. | Main |
| Can LLMs Generate Novel Research Ideas? | 2024 | https://arxiv.org/abs/2409.04109 | Human study comparing LLM-generated and expert NLP research ideas; finds novelty/feasibility trade-off and evaluation issues. | Main |
| Literature-Based Discovery / Arrowsmith lineage | 1980s–present | https://pmc.ncbi.nlm.nih.gov/articles/PMC7924697/ | Historical basis for literature-derived hypothesis discovery. | Background |

### 10.6 Surveys, Position Papers, and Critical Views

| Work | Year | Link | Use |
|---|---:|---|---|
| From Automation to Autonomy | 2025 | https://arxiv.org/abs/2505.13259 | Taxonomy of LLMs in scientific discovery. |
| Towards Scientific Intelligence | 2025 | https://arxiv.org/abs/2503.24047 | Survey of LLM-based scientific agents, architectures, benchmarks, and challenges. |
| Agentic AI for Scientific Discovery | 2025 | https://arxiv.org/abs/2503.08979 | Broad agentic AI-for-science landscape. |
| Autonomous Agents for Scientific Discovery | 2025 | https://arxiv.org/abs/2510.09901 | Vision paper connecting agents, scientists, language, code, and physics. |
| From AI for Science to Agentic Science | 2025 | https://arxiv.org/abs/2508.14111 | Domain-oriented autonomous scientific discovery framework. |
| Automated Scientific Discovery | 2026 | https://link.springer.com/article/10.1007/s10994-025-06955-2 | Historical view from equation discovery to autonomous discovery systems and autonomy levels. |
| EXHYTE process-centric survey | 2025/2026 | https://pmc.ncbi.nlm.nih.gov/articles/PMC12776506/ | Process framing: exploration, hypothesis, testing. |
| Agentic AI Scientists Are Not Built For Autonomous Scientific Discovery | 2026 | https://arxiv.org/abs/2605.08956 | Critical position paper on tacit knowledge, benchmark gaps, and physical feedback limitations. |
| Practical framework for autonomous AI agent research using open data | 2026 | https://clawrxiv.org/papers/2026.00013 | Critical autonomy taxonomy and reliability framing; use cautiously because venue/source is less established. |

## 11. Paper-Ready Comparison Table Draft

This is the table to convert into the paper. It should be shorter than the inventory and focus on the advisor’s contribution direction: **human/literature insight as a pre-run prior for autonomous scientific search**.

| Line of work | Representative works | Autonomous research loop? | Human / literature prior? | Controlled prior ablation? | Difference from EGAB |
|---|---|---:|---:|---:|---|
| Full AI-scientist systems | The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, AutoResearchClaw | Yes | Sometimes uses task/literature context or HITL feedback | Mostly no | EGAB isolates the pre-run insight prior as the manipulated variable before downstream search. |
| Human-in-the-loop research labs | Agent Laboratory, Virtual Lab, Claw AI Lab, AutoResearchClaw | Yes | Yes, through human ideas, feedback, oversight, or dashboards | Partially, but not focused on prior compilation | EGAB studies the memo-to-brief/policy channel itself, rather than a full lab platform. |
| Scientific co-scientists | AI co-scientist, Robin, BioDiscoveryAgent, SciAgents, Coscientist | Partially to fully | Literature and domain evidence are central | Usually no matched no-prior/prose/structured/irrelevant arms | EGAB is domain-general and focuses on downstream agent behavior under matched budgets. |
| ML/code research agents | MLR-Copilot, AIDE, AlphaEvolve, DeepEvolve, CodeEvolve | Yes | Often internal memory, retrieved code, or evaluator feedback | No researcher-insight prior isolation | EGAB provides a pre-run insight prior that can be plugged into these search loops. |
| Scientific-agent benchmarks | ScienceAgentBench, MLAgentBench, MLE-bench, EXP-Bench, RE-Bench, PaperBench, AIRS-Bench, CORE-Bench, DiscoveryWorld, FIRE-Bench, AutoResearchBench | Evaluation only | Usually task statement and benchmark data | No | EGAB can use these environments to measure route adoption, invalid actions, and budgeted endpoints. |
| Ideation systems | ResearchAgent, Scideator, IdeaSynth, IRIS, AI Idea Bench | Usually no downstream execution | Yes, mostly literature-grounded ideas and human feedback | Sometimes module ablations, not downstream search ablations | EGAB connects ideation insight to autonomous experimentation and evaluates behavioral effect. |
| Prior-aware optimization | Warm-start BO, meta-learned HPO, expert-prior BO | Formal optimization loop | Yes | Yes in HPO/BO settings | EGAB transfers the prior-quality question into textual, agent-readable scientific-search priors. |

## 12. Current Takeaway for EGAB Positioning

The expanded search makes the gap sharper, not weaker:

1. The field already has many systems that automate parts or all of scientific work.
2. Several systems include human feedback or literature search, but usually as part of a monolithic workflow.
3. Benchmarks increasingly emphasize executable, verifiable research tasks rather than paper-only generation.
4. The missing controlled question remains: **what happens if we hold the downstream agent, task, budget, and seeds fixed, but vary the quality and structure of the pre-run human/literature insight prior?**

Therefore the main contribution should be framed as:

> EGAB is not another autonomous scientist. It is a controlled prior-construction and evaluation layer for AI-scientist systems: it converts human/literature insight into auditable agent-readable briefing artifacts and measures whether those artifacts change early search behavior, budget efficiency, and downstream outcomes under matched arms.
