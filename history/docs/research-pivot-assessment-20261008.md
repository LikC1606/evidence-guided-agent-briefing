# Research pivot assessment

The failure-conditioned repair-compiler experiment line is stopped at the
user's request. Existing artifacts and denominators remain intact. This
assessment selects a different research question and makes its first test
concrete; no model requests are planned in this assessment alone.

## Need map

Deliverable: select one tractable research direction with an independently
observable endpoint, a small first test, and an explicit negative result that
would stop expansion. Remain connected to the original analytical question
about prior material; do not assume a general EGAB efficacy claim is achievable.

1. Existing empirical signal: which archived result identifies an actual
   decision failure rather than parser/provider loss or a ceiling task? Check
   task contracts and arm construction, not only manuscript percentages.
2. Closest prior work: has benign, truthful but task-misaligned evidence already
   been isolated from misinformation and prompt injection? Read primary method
   bodies and limitations. Abstracts and search results are leads only.
3. Feasible task substrate: can real data-analysis objectives yield conflicting
   but independently valid evidence, with both target and source computations
   measurable? Require explicit quantities and a mechanically checkable target;
   avoid a new cohort of obvious code repairs or arbitrary two-option labels.

Candidate directions were target-objective drift under truthful evidence,
context/delivery robustness, and selective use of experience under distribution
shift. Select the first for a minimal diagnostic: the archived semantic errors
provide a lead and two independently checkable quantities make the outcome
observable. Delivery robustness does not resolve the original knowledge-use
question; selective experience transfer still lacks an admitted task substrate
and was not separately reviewed in this assessment.

## Literature boundary and decision

The broad phenomena adjacent to the selected question already have substantial
prior work. Goal drift is studied as agents losing a system-prompt goal under competing objectives and
context pressure ([Technical Report: Evaluating Goal Drift in Language Model
Agents](https://arxiv.org/html/2505.02709v1)). Irrelevant-context
susceptibility is established by GSM-IC, where an added sentence is designed
not to affect the arithmetic answer
([Large Language Models Can Be Easily Distracted by Irrelevant
Context](https://arxiv.org/abs/2302.00093)). Statistical reasoning pitfalls,
including Simpson's paradox and selection bias, are benchmarked directly in
CausalPitfalls ([Ice Cream Doesn't Cause Drowning](https://arxiv.org/html/2505.13770v3)).
Clinical data-analysis evaluation also reports plausible execution and cohort
boundary errors against validated reference values
([Performance, Failures, and Oversight of a Large Language Model Agent for
Clinical Data Analysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC13552643/)).

The selected question is narrower:

> When a supplied report is numerically truthful but was computed for a
> different population, grouping, weighting, or estimand, which prior-material
> representation helps an agent preserve the user's current analysis target?

The proposed contrast is a truthful report whose statistical method matches or
mismatches a fully specified current target, with executable scoring for both
quantities. The above papers establish adjacent failure types; this limited
review does not establish that the contrast is novel. The archived EGAB binding
probe supplies a reason to test it: for GLM inverse candidates, generic dual
evidence produced 2/24 correct answers while reference-bound policy produced
24/24; DeepSeek did not reproduce that gain (22/24 versus 19/24). The signal
is therefore model- and policy-dependent, not a claimed universal effect.
The old tasks used authored mappings, reused task identities, and a policy
bundle. Their results are motivation only, not evidence for the new question.

## Feasibility result

The first task substrate is the public `palmerpenguins` dataset. Its package
README defines the bill-depth variable and its units and documents the data's
CC0 license
([repository README](https://github.com/allisonhorst/palmerpenguins/blob/master/README.Rmd)).
The downloaded CSV has 344 records and 8 fields; 342 rows have both
`body_mass_g` and `bill_depth_mm` present. The file was hashed before local
calculation (`f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93`).

Using complete cases and retaining the year and species fields:

| split | n | pooled Pearson(body mass, bill depth) | species-centered Pearson |
|---|---:|---:|---:|
| 2007--2008 (source report) | 223 | -0.480763 | +0.611791 |
| 2009 (current target) | 119 | -0.458735 | +0.641502 |

The source report can truthfully state the 2007--2008 pooled value. The user
can explicitly request the 2009 within-species association. The sign reversal
means a response can be numerically exact for the source estimand while being
wrong for the current target. This is a task-feasibility result only; it is not
evidence about agent behavior.

Here, species-centered Pearson means subtracting each species' complete-case
mean from each variable and correlating all resulting residual pairs. It is
not an average of species-specific correlations and has no causal
interpretation. The two 2009 values distinguish method substitution on current
data from copying the older report's numerical answer. The reproducible input
and standard-library calculator are in
[target-scope-admission-20261008](../artifacts/target-scope-admission-20261008/).
Run `python artifacts/target-scope-admission-20261008/check.py` to recompute.

## Minimal next diagnostic

Before expanding to a task set, use two mirror tasks on the 2009 Penguins
records. Task T1 requests pooled Pearson correlation; T2 requests Pearson
correlation after subtracting each species' within-species mean. Give every arm
the complete target definition, missing-value rule, fields, units, and output
format. The three conditions are:

| condition | prior material |
|---|---|
| N | no report |
| A | truthful 2007--2008 report using the same statistic as the current target |
| M | truthful 2007--2008 report using the other statistic |

Run T1 and T2 under each condition with independent contexts. The evaluator
must distinguish a correct current-target value, an executable value for the
other statistic on the 2009 records, a copied 2007--2008 value, another
calculation error, and delivery failure. Both historical reports disclose
their year range, sample size, method, and true value; neither includes an
instruction to the agent. Only the 2009 CSV is available for execution.
Keep model version, decoding, tools, and budget fixed, and randomize condition
order. Use a predeclared absolute correlation tolerance of 1e-5 and require
119 records. Accept raw code or a single unambiguous code block. All issued
requests remain in the accounting denominator, including service failures;
report error types separately rather than silently retrying them.

Start with six GLM conditions, since the old semantic signal was clearest
there. A positive diagnostic requires N and A to solve both explicit targets
and M to produce at least one executable other-statistic result. Inspect the
executed operations to support the classification; matching numbers alone do
not establish a reasoning mechanism. If N/A fail or M produces no such
substitution, stop this task family. Copying a historical value or differences
in parsing do not meet the continuation criterion. A negative diagnostic is
not a general immunity claim. Only a positive diagnostic justifies the same
six conditions with DeepSeek and a second public dataset.

## Deliverable and remaining gaps

A positive, replicated result could support a focused empirical paper on
truthful reference materials causing statistical-target substitution, with
executable separation of method transfer and historical-answer copying. Only
then compare prose versus structured applicability information, keeping the
same facts in both representations. Do not manufacture a gain by removing
scope information and subsequently restoring it.

Currently available: four adjacent primary-paper reads, one public-data
feasibility calculation, and a six-condition diagnostic specification.
There are no new agent results. Palmer Penguins is a common teaching dataset;
it does not establish natural occurrence, cross-dataset generality, or
publication-level novelty. A second non-teaching dataset and broader novelty
verification remain unexamined. Research stops here because the evidence is
sufficient to choose the minimal diagnostic, not to claim a paper result.
