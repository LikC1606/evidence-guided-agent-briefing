# Literature check for the compact analytical paper

Date: 2026-10-06. Uses the deep-research skill. This note updates the original
first-pass matrix; its earlier broad gap statements are not evidence of novelty.

## Need map and evidence standard

| Required question | Evidence required | Use in manuscript |
|---|---|---|
| What is the closest work on reusable experience and workflow priors? | Primary method text and ablations, not abstract-only novelty comparisons | Position ExpeL and Agent Workflow Memory as established transfer approaches |
| What does an executed or attributed check certify? | Explicit reference/feedback scope in primary work, plus our saved reference audits | Distinguish report truth from current-task agreement |
| What task population does the scientific evaluation cover? | Official dataset documentation and actual split artifacts | Within-dataset development analysis; neither official folds nor external-domain replication |

## Newly read primary bodies

**ExpeL**, Zhao et al. (2023),
https://arxiv.org/html/2308.10144. Sections 4.1–4.2 describe collecting
trial-and-error experience, extracting insights through comparisons of success
and failure, and retrieving successful trajectories for execution on new tasks.
Insight operations include adding, editing, upvoting, and downvoting; removing
low-valued insights acknowledges that even successful experience can be
suboptimal or misleading. The transfer procedure adapts insights using target
examples. This already supports experience transfer. Our paper cannot present
historical evidence transfer or reusable advice as a new concept.

**Agent Workflow Memory**, Wang et al. (2024),
https://arxiv.org/html/2409.07429. Section 2 defines workflows with descriptions
and action steps, acquired offline or from evaluator-accepted online experience.
Section 3 includes WebArena and cross-task/site/domain Mind2Web evaluation.
Sections 4.1–4.2 examine abstraction/subroutines and descriptive formats.
Its contribution is evaluated workflow memory; our fixed two-option study is
far narrower. The defensible distinction is measuring target authority, actual
method realization, endpoint utility, and the same-information simple-rule
comparator, rather than claiming a stronger memory system.

**Matbench official repository documentation**,
https://raw.githubusercontent.com/materialsproject/matbench/main/README.md.
The primary README describes thirteen tasks and gives the dataset reference:
Dunn, A.; Wang, Q.; Ganose, A.; Dopp, D.; Jain, A. (2020), *Benchmarking Materials
Property Prediction Methods: The Matbench Test Set and Automatminer Reference
Algorithm*, npj Computational Materials 6, 138,
https://doi.org/10.1038/s41524-020-00406-3. Our splits are custom composition-group
splits and should not be described as official benchmark evaluations.

## Existing evidence and metadata verification

The prior primary-source synthesis for RAG, ReAct, Reflexion, Self-Refine,
CRITIC, self-correction, RARR, MemGPT, and Lost in the Middle remains in
`docs/prior-material-literature-evidence-matrix.md`. Human advice-taking findings
remain adjacent evidence and are not used to identify an internal agent mechanism.

ArXiv citation-title, citation-author, and citation-date fields were checked at
the corresponding `/abs/` pages for all twelve arXiv sources in the compact
paper and for Voyager retained in the historical bibliography. This is metadata
verification, not a claim that every body was newly read in this pass.
It corrected erroneous author lists for RARR, MemGPT, CRITIC, Lost in the Middle,
and Voyager and completed Self-Refine and self-correction author lists.
ExpeL, Agent Workflow Memory, Matbench, and DS-1000 were added to the BibTeX
library. DS-1000's metadata comes from https://arxiv.org/abs/2211.11501.
The main text cites its 2022 arXiv version; the adapted operations remain
authored contracts, not original benchmark questions.

The compact paper uses thirteen numbered sources. ExpeL and Agent Workflow
Memory are cited by their arXiv-version years; no venue-based originality claim
is made. RARR's attribution/correctness distinction is adjacent to our
reference/target distinction and does not itself demonstrate report interference.

## Supported position and remaining gap

Our results support a bounded empirical analysis of three decision roles and
their failure cases. The transfer benefit is small, selected, and matches a
deterministic rule. Broader scientific-task coverage, an externally validated
selector, and autonomous EGAB efficacy remain unmeasured. These limitations
belong in the paper; they cannot be repaired by broad claims about gaps in the
literature or by citing more related work.
