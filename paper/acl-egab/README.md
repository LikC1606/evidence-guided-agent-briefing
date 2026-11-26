# EGAB paper draft

*Evidence-Guided Agent Briefing: Runtime Feedback from Observed Tool
Results* is an anonymous English manuscript in ACL
review format.

## Build

Place the official [ACL style files](https://github.com/acl-org/acl-style-files)
`acl.sty` and `acl_natbib.bst` beside `main.tex` and
`references.bib`. With a TeX Live installation that includes `lineno`,
`natbib`, `microtype`, and Latin Modern fonts, run:

```sh
pdflatex -interaction=nonstopmode -halt-on-error main.tex
bibtex main
pdflatex -interaction=nonstopmode -halt-on-error main.tex
pdflatex -interaction=nonstopmode -halt-on-error main.tex
```

## Evidence behind the manuscript

| Manuscript claim | Source |
| --- | --- |
| Native agent versus native agent with EGAB on ToolHop, BFCL, BixBench, SciBench, and AppWorld (Table 1), diagnostic exclusion, code provenance | [Baseline comparison results](../results/agent-baseline-comparison-20261126.md) |
| Qwen3.5-27B AppWorld attribution results, scope-history follow-up, tool cost, exact reads on Dev | [Pagination instruction and receipt results](../results/appworld-agent-pagination-instruction-20261120.md) · [Frozen protocol](../../research/appworld-pagination-prompt.md) |
| Gemma 4 31B IT comparison | [Cross-model results](../../research/appworld-cross-model.md#replication-against-the-explicit-pagination-instruction) |
| Live continuations with action recovery in both arms | [Matched page review and audit commands](../../research/appworld-matched-page-review.md) |
| Four additional small models and the 2B run | [Additional checkpoint results](../results/appworld-additional-small-models-20261121.md) · [Small Qwen comparison](../results/appworld-small-qwen-20261120.md) |
| Independent reviewer on Dev | [Adaptation and paired audit](../../research/appworld-independent-review.md) |
| BFCL catalog change, exact prior receipts, and request quotation | [Catalog change results and replay archives](../results/agent-tool-catalog-change-20261126.md) |
| Silent-output rule and more directive print suggestion | [BixBench and SciBench continuation results](../results/agent-silent-output-feedback-20261125.md) |
| Mixed success and failure in a tool batch | [BFCL, ToolHop, and AppWorld Dev matched continuations](../results/agent-receipt-scope-20261125.md) |
| BFCL prerequisite setting | [Prerequisite evidence results](../results/agent-prerequisite-evidence-20261126.md) |

The [AppWorld reproduction guide](../acl-appworld/REPRODUCE.md) describes
how to recompute the aggregates and how the native grader and archived
prefixes are used. The single-rule continuations in the appendix report reconstructed
scores. They combine regraded continuations with the archived scores
of tasks whose trajectories were left untouched. Each report describes
the archived configurations and the number of eligible forks. The
paper uses original benchmark scoring within each comparison. Its
BixBench results cover the Python objective subset.

The primary AppWorld results are based on one recorded inference seed
and complete original test splits. The history-only control was
collected as a follow-up.
The adviser rules were developed on the same benchmarks used in the
baseline comparisons; the results file lists the diagnostic tasks and
the scores without them.
