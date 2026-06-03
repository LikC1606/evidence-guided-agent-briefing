# References Shortlist

This shortlist is the recommended citation pool for the EGAB paper. The main paper should cite only the most relevant 25--35 works; the broader inventory remains in `docs/ai-scientist-related-work-inventory.md`.

## Citation Rules

- Use references to support the gap: existing systems automate or benchmark scientific search, but do not isolate human/literature insight as a controlled pre-run prior.
- Use Bayesian optimization and HPO prior papers only as conceptual motivation for sample-efficient search, not as proof that LLM research agents literally perform Bayesian optimization.
- Do not over-cite every AI-for-science system; prioritize works that clarify EGAB's boundary.

## Core AI-Scientist Systems

| Priority | Work | Why cite |
|---|---|---|
| Must | The AI Scientist | Establishes end-to-end automated AI research as the core problem setting. |
| Must | AI Scientist-v2 | Supports the view of AI science as progressive search over candidate experiments. |
| Must | DeepScientist | Closest goal-oriented autonomous discovery framing for long-horizon research optimization. |
| Must | AI-Researcher / Scientist-Bench | Connects autonomous research generation with benchmark-style evaluation. |
| Should | Agent Laboratory | Closest human-provided idea plus agent research pipeline neighbor. |
| Should | MLR-Copilot | ML research automation with idea, code, execution, and debugging agents. |
| Should | AutoResearchClaw | Recent full-loop autonomous research system with repair and verification mechanisms. |
| Optional | AgentRxiv | Useful for cumulative agent science, but not central to pre-run priors. |

## Scientific Co-Scientists and Domain Agents

| Priority | Work | Why cite |
|---|---|---|
| Must | AI co-scientist | Strong hypothesis-generation and debate-based scientific co-scientist reference. |
| Must | Virtual Lab | Strong human-in-the-loop scientific lab example. |
| Must | Coscientist | Early high-impact tool-using autonomous chemical scientist. |
| Should | ChemCrow | Tool-augmented chemistry agent; useful for domain-tool context. |
| Should | BioDiscoveryAgent | Closed-loop biological perturbation design with literature and critique. |
| Should | SciAgents | Materials-discovery agent using ontology and multi-agent reasoning. |
| Optional | Robin | Strong end-to-end scientific discovery example with lab validation. |

## Benchmarks and Evaluation Environments

| Priority | Work | Why cite |
|---|---|---|
| Must | MLAgentBench | ML experimentation-agent benchmark with trace-level process relevance. |
| Must | MLE-bench | Objective ML-engineering benchmark with endpoint metrics. |
| Must | ScienceAgentBench | Data-driven scientific discovery benchmark. |
| Must | EXP-Bench | Directly aligned with AI research experiment execution. |
| Should | RE-Bench | Open-ended ML research-engineering tasks with human-expert comparison. |
| Should | PaperBench | Paper replication benchmark with rubric-based grading. |
| Should | CORE-Bench | Computational reproducibility benchmark. |
| Optional | DISCOVERYWORLD | Simulated scientific discovery environment. |

## Ideation and Literature-Synthesis Systems

| Priority | Work | Why cite |
|---|---|---|
| Must | ResearchAgent | Literature-grounded research idea generation with review/refinement. |
| Must | Scideator | Human-LLM scientific ideation through paper-facet extraction and recombination. |
| Must | IdeaSynth | Literature-grounded feedback for iterative idea development. |
| Must | IRIS | Interactive HITL ideation with search and feedback. |
| Should | STORM | Structured literature/survey generation; closest synthesis-stage reference. |
| Should | AutoSurvey | Automated survey construction and literature organization. |
| Should | AutoSurvey2 | Useful if discussing improved retrieval, organization, and synthesis strategies. |
| Optional | Can LLMs Generate Novel Research Ideas? | Important cautionary reference on novelty/feasibility and human evaluation. |

## Prior-Aware Optimization Motivation

| Priority | Work | Why cite |
|---|---|---|
| Must | Warm Starting Bayesian Optimization | General framing that prior information can improve early optimization. |
| Must | Initializing Bayesian Hyperparameter Optimization via Meta-Learning | Concrete HPO evidence for sample-efficiency from prior configurations. |
| Should | Warmstarting Model-Based Algorithm Configuration | Prior runs for expensive configuration search. |
| Should | Prior-Guided Bayesian Optimization | Expert/input-region priors in Bayesian optimization. |
| Optional | Dynamic priors for BO/HPO | Useful analogy for prior influence that should decay as evidence accumulates. |

## Survey and Positioning References

| Priority | Work | Why cite |
|---|---|---|
| Should | From Automation to Autonomy | Taxonomy for AI-for-science autonomy. |
| Should | Towards Scientific Intelligence | Survey of scientific agents, architectures, and benchmarks. |
| Should | Agentic AI for Scientific Discovery | Broad agentic AI-for-science landscape. |
| Optional | Automated Scientific Discovery | Historical framing from equation discovery to autonomous discovery systems. |
| Optional | Agentic AI Scientists Are Not Built For Autonomous Scientific Discovery | Critical perspective on tacit knowledge and benchmark limitations. |

## Minimal Main-Paper Set

If space is tight, cite this minimal set first:

- AI-scientist systems: The AI Scientist, AI Scientist-v2, DeepScientist, AI-Researcher, Agent Laboratory.
- Benchmarks: MLAgentBench, MLE-bench, ScienceAgentBench, EXP-Bench, RE-Bench, PaperBench.
- Ideation/synthesis: ResearchAgent, Scideator, IdeaSynth, IRIS, STORM, AutoSurvey.
- Optimization priors: Warm Starting Bayesian Optimization, meta-learned Bayesian HPO, Prior-Guided Bayesian Optimization.

## Missing Before Submission

- Convert this shortlist into BibTeX with stable arXiv, DOI, or project URLs.
- Verify publication venues and years before camera-ready submission.
- Keep uncited inventory items out of the main text unless they sharpen the EGAB gap.
