# DS-Agent: closest data-science prior-work boundary

2026-10-06. Narrow primary-body check, using the already applied deep-research
workflow. Need: does prior work already improve scientific/data-science code
with expert procedural cases and feedback, and what evidence remains distinct?

Read source: https://arxiv.org/html/2402.17453 . Saved complete HTML/text and
section excerpts: `paper/analysis/results/prior_science_agent_literature/`.
The rendered body identifies version 5 dated 28 May 2024, title *DS-Agent:
Automated Data Science by Empowering Large Language Models with Case-Based
Reasoning*, authors Siyuan Guo, Cheng Deng, Ying Wen, Hechang Chen, Yi Chang
and Jun Wang. This metadata is used for citation, not originality evidence.

Direct body evidence:

- Section 3.1, Human Insight Case Collection: expert technical reports and
  high-ranked code from text, time-series and tabular Kaggle competitions
  become textual cases; code is summarized into insights.
- Section 3.1, Retrieve/ReviseRank/Reuse/Revise/Retain: cases inform experiment
  plans, retrieval is adjusted against execution feedback, and successful
  solutions are retained for reuse.
- Section 4.2.2: `w/o ReviseRank` retains initial retrieved ranking and
  `w/o CBR` generates plans without human insights. Both are explicit
  controls for the broader experience/feedback approach.
- Sections 4.3.1--4.3.2: deployment compares zero-shot, random one-shot and
  retrieved cases, with task-specific metrics as well as one-pass delivery.
  This establishes that delivery and quality are both evaluated in earlier
  data-science-agent work; our distinction is not first awareness of them.

Synthesis with ExpeL/AWM/Memory Transfer Learning: retrieving useful expert
procedures, transferring experience, and revising against feedback are
established. Our frozen fact/construction modules ask a smaller observable
question: which added text changes endpoint quality when the same initial
program already contains relevant invariants? The independent column-mask
diagnostic can test a simple representation explanation, but does not
identify an internal knowledge state or text-treatment mediation.

Limit: one additional nearest-work body, not an exhaustive priority search.
Neither a positive factorial nor a working PDF proves top-tier novelty.
Evidence status: source body read; method/ablation scope established; stop
this search branch because the required comparison is now directly grounded.
