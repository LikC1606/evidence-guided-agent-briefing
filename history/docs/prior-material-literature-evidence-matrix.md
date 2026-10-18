# Prior Material Literature Evidence Matrix

**Status:** first-pass matrix  
**Date:** 2026-10-02  
**Evidence labels:** `direct_agent` = evidence about LLM/Agent behavior;
`adjacent_human` = human-AI or decision-support evidence used only as analogy;
`repository_motivating` = local development evidence; `proposed` = analytical
inference requiring future validation.

| Source | Evidence type | Direct finding used in this paper | Mechanism / failure mode | Transfer boundary |
|---|---|---|---|---|
| Lewis et al., 2020, [RAG](https://arxiv.org/abs/2005.11401) | `direct_agent` | External non-parametric memory improves access to current task knowledge; retrieval quality and amount condition the gain | Relevance, provenance, saturation | Knowledge-intensive NLP, not open-ended research search |
| Yao et al., 2023, [ReAct](https://arxiv.org/abs/2210.03629) | `direct_agent` | Interleaved reasoning and action lets the model obtain external evidence and reduce hallucination/error propagation | Tool feedback, action selection | Search/tool tasks with observable external state |
| Shinn et al., 2023, [Reflexion](https://arxiv.org/abs/2303.11366) | `direct_agent` | Verbal feedback stored in episodic memory can alter later attempts | Feedback memory, recovery | Feedback quality and task-specific evaluators matter |
| Madaan et al., 2023, [Self-Refine](https://arxiv.org/abs/2303.17651) | `direct_agent` | Feedback should be actionable and specific; generic feedback produced lower scores in the ablation | Actionability, specificity, generic-feedback failure | Self-feedback is not equivalent to objective feedback |
| Gou et al., 2023, [CRITIC](https://arxiv.org/abs/2305.11738) | `direct_agent` | Tool-interactive critique supplies verifiable correction signals | External verification versus unsupported self-correction | Tool and verifier quality remain prerequisites |
| Huang et al., 2023, [LLMs Cannot Self-Correct Reasoning Yet](https://arxiv.org/abs/2310.01798) | `direct_agent` | Intrinsic self-correction can fail or reduce reasoning performance without external feedback | False confidence, error persistence | Reasoning benchmark conditions; not every task has the same behavior |
| Wang et al., 2023, [Voyager](https://arxiv.org/abs/2305.16291) | `direct_agent` | Reusable skills are coupled with environment feedback and self-verification | Verified transfer, skill-library staleness | Embodied Minecraft environment |
| Gao et al., 2023, [RARR](https://arxiv.org/abs/2210.08726) | `direct_agent` | Better attribution does not guarantee correctness of the attributed claim | Provenance/correctness separation | Text generation and web research setting |
| Liu et al., 2023, [Lost in the Middle](https://arxiv.org/abs/2307.03172) | `direct_agent` | Information position in long context affects use, with a non-uniform position pattern | Context competition, position bias | Long-context QA and retrieval settings |
| Packer et al., 2023, [MemGPT](https://arxiv.org/abs/2310.08560) | `direct_agent` | Finite context requires explicit memory tiers, retrieval, writing, and eviction | Memory cost, retrieval and forgetting | Document analysis and multi-session dialogue |
| Wang et al., 2023, [LLM Agent Survey](https://arxiv.org/abs/2308.11432) | `direct_agent` | Agent systems combine planning, memory, tools, and evaluation as separable components | Boundary-setting taxonomy | Survey-level synthesis, not causal evidence |
| Goddard et al., 2012, [Automation Bias Review](https://pmc.ncbi.nlm.nih.gov/articles/PMC3240751/) | `adjacent_human` | Trust, workload, complexity, and advice presentation mediate over-reliance; information versus recommendation can matter | Automation bias, confidence signaling | Clinical and human decision-support literature |
| Lyell & Coiera, 2017, [Verification Complexity](https://pmc.ncbi.nlm.nih.gov/articles/PMC7651899/) | `adjacent_human` | Automation bias appeared in single tasks and was associated with high verification complexity | Cognitive load, monitoring failure | Human users; not direct Agent evidence |
| Bailey et al., 2023, [Weight of Advice](https://pmc.ncbi.nlm.nih.gov/articles/PMC11661855/) | `adjacent_human` | Perceived advisor quality changes advice weight; inaccurate advice can be over-weighted when perceived as high quality | Quality-signaling and anchoring | Judge-advisor experiments, not LLM execution |
| Vasconcelos et al., 2023, [Explanations and Overreliance](https://doi.org/10.1145/3579605) | `adjacent_human` | Explanations can reduce over-reliance under some decision conditions | Explanation as verification support | Human decision study; effect is condition-dependent |
| Vaccaro et al., 2024, [Human-AI Combinations](https://pmc.ncbi.nlm.nih.gov/articles/PMC11659167/) | `adjacent_human` | Across 106 studies, human-AI combinations were on average below the better individual system, especially for decision tasks | Complementarity failure, automation bias | Human participants and heterogeneous tasks |
| Wang et al., 2017, [Warm Starting BO](https://arxiv.org/abs/1608.03585) | `adjacent_human` | Cross-task prior information can reduce expensive optimization cost when task relatedness holds | Warm start, transfer mismatch | Numeric BO rather than language-mediated planning |
| Repository DS-1000 round 2, [RESULTS](../plan/egab-multiframework-r2-20260929/RESULTS.md) | `repository_motivating` | Evidence-bearing arms improved over base modestly, while structured EGAB did not beat matched prose | Content versus structure, headroom | Development result; not confirmatory generalization |
| Repository BixBench / SciBench screens, [RESULTS](../plan/egab-multiframework-r2-20260929/RESULTS.md) | `repository_motivating` | Floor and ceiling tasks showed no room for a prior effect | Headroom boundary | Small screened samples and backend limitations |

## Synthesis

The direct Agent literature supports a common pattern: external information is
most useful when it changes a concrete action and can be checked against an
external observation. The same literature also shows that memory, context length,
and self-evaluation are bottlenecks. The adjacent human literature adds a risk
mechanism: high-confidence advice can increase reliance precisely when checking
it is expensive. These strands motivate treating prior quality and prior harm as
separate estimands.

The local EGAB results provide a useful negative control for the paper: matched
prose and structured material did not show a reliable structure advantage. They
therefore motivate a content/format decomposition rather than a claim that
structured cards are intrinsically superior.

## Open Evidence Gaps

- Few Agent studies independently manipulate prior content, rendering, and
  feedback while preserving the legal action space.
- Prior utilization is often inferred from final accuracy rather than measured
  from action traces.
- Incorrect, stale, or irrelevant priors are under-tested relative to correct
  priors.
- Human automation-bias findings need direct Agent-specific tests before being
  treated as more than an analogy.
- Capability floor/ceiling and task headroom are rarely included as explicit
  moderators.

## Statistical Estimand Clarification

| Source | Evidence type | Direct finding | Application and boundary |
|---|---|---|---|
| Frangakis and Rubin (2002), [Principal Stratification in Causal Inference](https://pmc.ncbi.nlm.nih.gov/articles/PMC4137767/) | statistical method, not agent efficacy evidence | Sections 2--3 distinguish arm-specific posttreatment-adjusted comparisons from causal effects on strata defined by joint potential posttreatment values; equal marginal rates do not imply identical groups. | Artifact validity is a treatment-dependent observable. Pre-specifying its rule does not remove selection; common-valid saved stochastic calls are descriptive, not automatically an always-valid causal stratum. |

Primary body read on 2026-10-07 (Summary and Sections 2--3); DOI
`10.1111/j.0006-341x.2002.00021.x`. The selection issue is an established
statistical result. PUA contributes its application to agent endpoint audits,
four-partition delivery accounting, and separate planned-request operational
loss; it does not claim a new principal-stratification theorem.
