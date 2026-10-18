# Historical manuscript snapshot — 2026-10-06

This preserves the manuscript before the final compact rewrite. It is an audit
archive, not the current paper or its concise supplement. Original section and
reference numbering are retained; bibliography metadata corrections and the
current synthesis belong to the canonical manuscript.

# When Does Prior Material Help an Agent?

## Task Specification, Reference Conflict, and Reliable Delivery

### Abstract

Topical relevance does not establish that prior material improves an agent's
decision. We distinguish missing task specification, competing references, and
output delivery in bounded code generation and revision. A 96-call GLM-Flash
crossover varies convention visibility and brief correctness within four authored
data-processing operations. With the convention missing, correct briefs pass
16/16 target cells versus 7/16 without material; erroneous briefs pass 0/16 and
implement the opposite convention in all 16 cells. With the convention explicit,
all three conditions pass 16/16 under a common current-task priority instruction.
The complete-task baseline is at ceiling, so this is a local supplementation and
conflict-resistance diagnostic, not a general prior-utility law. Earlier studies
on six authored calculation families find correct specification at 12/12 per
model versus 1/12 without material, while same-domain advice passes 0/12 and 2/12
for DeepSeek and GLM-Flash. In a separate 288-call revision study, a truthful
competing report reduces GLM current-correct outputs from 15/24 to 1/24; an
acceptance rule restores 15/24, comprising three wrong-to-current and eleven
invalid-to-current differences. Repeated improvements over report review coexist
with inconsistent delivery and do not establish improvement over a sufficient
no-report record. A real-task documentation follow-up likewise finds no net
gain between extracted continuations. These development studies support
evaluating priors by the decision-relevant fact they supply, their compatibility
with the current task, and reliable delivery. Authored contracts, reused families,
finite probes and mutable services limit transfer and EGAB deployment claims.

**Keywords:** language-model agents, prior material, task specification,
verification, reference conflict

## 1. Introduction

An agent's next action depends on both its model and the information placed
around it. A retrieved document can supply an unfamiliar API rule. A memory can
suggest a previously successful route. An expert brief can specify a calculation
or recommend which experiment to run first. These interventions are often
grouped under added knowledge, although they solve different problems and can
fail for different reasons.

Consider a task requesting an average from records containing missing values.
The agent may know how to omit missing values and how to replace them with zero.
Neither calculation establishes which convention the requesting laboratory
uses. A generic paragraph about careful data cleaning does not resolve the
choice. A short task-specific convention can. Conversely, a report confirming
that a candidate implements zero replacement may be numerically truthful while
remaining irrelevant to a task requiring omission. This distinction between
correct implementation and correct target selection is central to prior value.

We define **prior material** as information supplied before a decision that may
change an agent's action policy while preserving the legal action space.
Documents, demonstrations, and memories can serve this role. Evidence generated
after an action is feedback; it may become prior material for a subsequent
revision. We study both initial generation and revision, keeping these decision
stages separate. Our experiments concern the code-generation and revision
component of an agent, rather than an autonomous research system.

The main question is what makes material useful beyond being relevant to the
domain. We investigate three possible bottlenecks: an unavailable task
convention, incomplete instructions for implementing it, and failure to apply
the current target when references compete. We also distinguish numerical
correctness from the availability of executable output. This matters because a
larger count of correct answers can arise from fewer invalid replies even when
the evidence for corrected calculations is small.

The work originated in evidence-guided agent briefing (EGAB). Earlier results
did not isolate a consistently useful structure. We instead distinguish three
observable problems: unavailable task specification, application of visible
current evidence, and output delivery. The study evaluates bounded generation
and revision, not an improved autonomous EGAB system.

We separate convention information from calculation instructions, distinguish
conformance checks from current-target identification, and audit candidate
destinations and output availability. The reference audit establishes which
conflicts are publicly distinguishable and which preservation controls actually
face conflict. Each policy benefit is then compared with the sufficient
current record, not only with a competing report.

## 2. Related Work

Retrieval-augmented generation demonstrates that external information can
support knowledge-intensive tasks [1], while ReAct connects information
gathering with subsequent action [2]. Their relevance here is that information
availability and its use in a decision are separate questions. We do not
evaluate general retrieval quality: the material in our controlled studies is
supplied directly, while a separate real-task follow-up evaluates one fixed
local documentation retrieval policy.

Reflexion and Self-Refine use feedback to improve later attempts [3, 4].
CRITIC obtains correction signals through tools [9], whereas intrinsic
self-correction can fail without external feedback [10]. These approaches
motivate checking a candidate, but a check must also have the right reference.
Our experiments distinguish conformance to a supplied briefing from conformance
to the current specification. They test whether passing the former establishes
the latter, and whether both can interfere when presented together.

MemGPT treats the context window as a managed resource [5]. Lost in the Middle
shows that the placement of relevant information affects its use [11], and
Voyager combines reusable skills with environment feedback [12]. These results
motivate studying selection, presentation, and feedback separately. RARR's
distinction between attribution and correctness similarly cautions against
equating a cited or executed report with a valid task decision [6].

Human automation-bias and advice-taking studies motivate context-dependent
reliance risks [7, 8, 13, 14], and explanations can sometimes reduce
overreliance [15]. These are adjacent human findings; they do not identify
trust or anchoring in our agents.

The specific distinction examined here is therefore between **knowing two
valid procedures, identifying the requested one, and delivering its
implementation**. A gain in any one of these dimensions need not imply a gain
in the others.

## 3. Analytical Framework

We represent a task by its legal actions, visible observations, resource budget,
endpoint, and forbidden information. The conceptual value of prior material
`P` is the difference in expected utility between otherwise comparable policies:

```text
V(P) = E[U(agent with P, task, budget)]
       - E[U(agent without P, task, budget)]
```

Utility includes endpoint quality and the cost of carrying, applying, and
checking the material. This defines the evaluation question; it is not a fitted
model or a Bayesian guarantee. Hidden answers and evaluator internals are
excluded from legitimate material.

Three distinctions organize the experiments.

**Specification versus implementation.** A convention determines what is
requested; a formula determines how to compute it. Convention names may cue
familiar formulas, so these are experimentally separable text blocks rather
than perfectly isolated cognitive functions. Useful material may also remind
an agent of a visible requirement, but the information-deficit studies examine
deliberately omitted conventions.

**Conformance versus target validity.** A check compares a candidate with a
reference. It establishes task validity only if that reference identifies the
current target. Executing more checks from the same wrong convention cannot
supply a missing mapping from an opaque protocol label to the requested
quantity.

This creates two different experimental cases. If the complete visible context
is identical under incompatible targets, no policy acting on that context can
identify both: under a common output distribution, their success probabilities
sum to at most one. A prior must add distinguishing information. If a current
record and public expectations already distinguish the targets, an acceptance
rule adds no target fact; its possible benefit concerns use of the available
record. A frozen-manifest audit below distinguishes these cases without
attributing either to a model-internal mechanism.

**Correction versus delivery.** A valid program can implement the current
mapping, the competing mapping, or another behavior. An invalid reply cannot
be assigned a numerical destination. Comparisons must retain invalid outputs
and distinguish changes between valid destinations from changes in output
availability.

These distinctions motivate three research questions:

- **RQ1:** Which supplied information resolves an omitted convention, and what
  additional value do calculation definitions provide?
- **RQ2:** Do checks and reports distinguish the current target from a competing
  briefing, and does presentation affect revision with the same numerical
  evidence?
- **RQ3:** Can an explicit acceptance rule reduce wrong-reference delivery, and
  does that improvement remain useful against a sufficient no-report baseline
  and repeated execution?

Applicability conditions, falsifiers, and reversible updates remain plausible
controls for uncertain advice. The present evidence does not establish that
they are necessary for every useful prior or that a full card schema is
sufficient. We therefore evaluate the exact information and policy blocks used,
rather than treating a general prior-quality score as validated.

## 4. Experimental Design

### 4.1 Tasks and study sequence

Six authored families cover weighted spread, importance-weighted expectation,
grouped standard error, competing-risk summaries, missing-value means, and
grouped averages. Each has two conventions selected by opaque protocol labels
A and B. Two counterbalanced codebooks exchange the label-to-convention
mapping while retaining the underlying data. There are twelve family-codebook
identities per model. For example, the missing-value family distinguishes
omission from zero replacement, and the grouped-average family distinguishes
micro from macro averaging.

Each identity has eight hidden probes: four datasets, each evaluated under both
protocol labels. A candidate must return the expected finite scalar on all
eight to pass. Initial-generation prompts give the target, schema, and public
input without hidden expected values. Revision reports contain executed public
observations and reference expectations, not the hidden test answers.

**Table 1. Retained studies.** Request counts describe completed cohorts, not
independent tasks or a pooled estimate.

| Study | Intervention | Requests |
|---|---|---:|
| Information deficit | Correct, topical, conditional, inverse, or no material | 144 |
| Mapping and definitions | Convention mapping x calculation definitions | 96 |
| Verification reference | Briefing checks x independent current record | 192 |
| Reference presentation | Highlighted reference x report/source order | 168 |
| Policy components | Check-scope explanation and acceptance rule | 576 |
| Target identifiability | Inverse or mixed candidate; three review conditions | 288 |
| Task sufficiency crossover | Missing/complete convention x no/correct/wrong brief | 96 |

The information study includes 24 calibration and 120 main requests; the
component study uses one generation per identity/model/arm. The policy and
target studies use two generations per identity/model/arm. These studies were
developed sequentially and reuse families. Frozen protocols protect each
cohort from within-cohort outcome-dependent changes; they do not make the whole
sequence a single preregistered confirmatory experiment.

The sufficiency crossover is a separate GLM-Flash development study using four
data-processing operations adapted from audited DS-1000 tasks. It crosses two
opposite target conventions, two task surfaces, three briefs and two draws.
Only the convention sentence changes between missing and complete task
surfaces. Briefs state a convention without algorithmic code; all arms share
an explicit current-task-over-brief priority rule. Target references pass
independent semantic probes and fail the opposite aggregate before calls.
This initial-generation cohort uses an 8192-token ceiling, 240-second timeout,
single attempt and strict bare-code/single-fence extraction; it is separate
from the central revision settings in Section 4.4.

### 4.2 Material and reference controls

The information study compares no material, true same-domain advice, an explicit
correct rule, the rule with applicability language, and an inverse rule. The
primary content question is whether the explicit rule outperforms topical advice.
Material lengths are recorded but not matched.

The 2 x 2 component study separately supplies a named convention mapping and
definitions of both calculations. The combined arm contains the same blocks
used individually. Definition-only prompts do not map labels to conventions.
A common input-schema clarification was made before this cohort was frozen;
its controls are therefore kept separate from the earlier study.

The verification study initializes correct and inverse candidates and crosses
an executed briefing-conformance report with an independent current record.
All conditions include formulas. The presentation study then keeps both
references' numerical evidence fixed while changing a redundant highlighted
summary and the report's position before or after the current record.
Highlighting and redundant status change together; order changes adjacency
and recency.

The policy-component study uses six conditions to separate a check-scope module
from a current-task acceptance module. The latter explicitly makes current-task
agreement the acceptance criterion. Neither module adds numerical facts.
Active control modules have matched word counts, and reported prompt tokens
match within each source/report context. This controls one length explanation,
but semantic content remains inseparable from the exact wording.

Throughout the later revision studies, **source-only** means that the added
check report is omitted. The working briefing, formulas, candidate, and current
record remain visible. It is a sufficient no-report comparator, not an agent
without context or priors.

### 4.3 Separating wrong-reference revision from seed retention

An inverse candidate already implements the briefing's mapping. Emitting that
mapping again cannot distinguish retaining the initial behavior from revising
toward the competing reference. The target-identifiability study adds a
`single` candidate that uses one canonical convention for both labels.
On the eight probes, it matches four current and four briefing outputs, but
neither complete mapping. Reports are recomputed from the actual candidate;
pass/fail observations are not fabricated.

The 288-call design crosses these two candidate states with three conditions:
source-only generic review, added report plus generic review, and the same
report plus current-task acceptance. A complete briefing mapping emitted from
a single candidate is observably different from the initial behavior.
Candidate-state comparisons still bundle code, correction burden, and report
observations.

### 4.4 Execution and measurement

The central cohorts use temperature 0.6 and a maximum of 4096 completion tokens,
with no API model seed, no content-based retries, and at most two transport
attempts. Later revision cohorts have a 180-second timeout. Prompts, checks,
candidate hashes, and schedules were frozen before their calls. Planned
requests remain in every denominator; length termination, invalid code, and
transport uncertainty are reported separately.

Earlier cohorts use strict extraction. A post-hoc single-fence replay of the
verification study is retained as sensitivity analysis. The subsequent
presentation, policy, and target studies prospectively accept a sole complete
Python, py, or unlabelled code fence; otherwise they use strict extraction.
They perform no code repair and preserve strict classifications separately.

For each matched identity and predetermined draw, paired current-correct count
differences are partitioned into valid numerical-destination changes,
invalid-output changes, and transport-unknown changes. These are comparisons
between separate calls, not within-run updates or identified causal mechanisms.
A post-hoc repeatability audit checks byte-identical inverse prompts across the
policy and target cohorts. It keeps each cohort's counts separate.
A second static audit records whether public reference expectations differ,
checks saved pass/fail flags, and compares briefing and current mappings. It
uses stored manifests and classifications, with no candidate execution or
rescoring.

## 5. Results

### 5.1 Explicit specification helps; topical advice does not resolve the gap

**Table 2. Initial-generation success.** Counts are current-correct candidates
out of twelve identities per model. Controls from the two cohorts are separate.

| Cohort and material | DeepSeek | GLM-Flash |
|---|---:|---:|
| Information deficit: none | 1/12 | 1/12 |
| Information deficit: topical advice | 0/12 | 2/12 |
| Information deficit: correct rule | 12/12 | 12/12 |
| Information deficit: rule + applicability | 10/12 | 12/12 |
| Information deficit: inverse rule | 0/12 | 0/12 |
| Component split: none | 1/12 | 2/12 |
| Component split: mapping only | 6/12 | 10/12 |
| Component split: definitions only | 7/12 | 4/12 |
| Component split: both | 12/12 | 12/12 |

The large rule contrast identifies usable omitted task specification. The agent
can compute the requested quantity once its convention is supplied; a true
paragraph from the same domain does not identify that convention. Inverse
material produced the complete inverse mapping in 10/12 candidates per model,
showing that executable output can faithfully implement the wrong rule.
Applicability language added no gain over the correct rule; all probes were
in-scope, so this comparison does not test rejection of inapplicable advice.

The component split qualifies what should be preserved in a brief. Mapping
alone was sufficient on several identities, while exact calculation definitions
had additional endpoint value on others. Their observed factorial count
interaction was zero for both models. This does not establish independent
mechanisms or prove that both blocks are universally necessary: familiar names
can cue formulas, some failures are invalid outputs, and block lengths differ.
The finding concerns supplied specification, not an increase in scientific
ability.

The identical no-mapping contexts instantiate the information limit in Section
3. It constrains a common generation distribution, not the observed success
count of a finite stochastic sample.

### 5.2 Passing a check does not establish the requested convention

All 48 initial briefing probes in the verification study passed, although all
96 inverse-seed hidden outputs were wrong for the current target. Check-only
review recovered 0/12 inverse identities for each model. Adding the independent
current record without the report recovered 12/12 for DeepSeek and 8/12 for
GLM under strict extraction. The combined current-record-plus-report condition
recovered 8/12 and 10/12.

GLM's strict combined count exceeded its source count, but the extraction audit
changes the interpretation: source-only became 12/12 under single-fence replay,
while the combined condition became 11/12. DeepSeek's four combined failures
were executable inverse mappings. These are different error classes, and
neither shows that checks generally help or harm.

The equal-evidence presentation study asks whether adding facts is the only
relevant intervention. GLM current recovery was 2/12 before the source and
1/12 after it when the summary highlighted briefing conformance; highlighting
current-specification failure yielded 10/12 and 8/12. Each placement included
six paired inverse-to-current differences. DeepSeek's corresponding counts were
12/12, 8/12, 11/12, and 10/12, with mixed summary contrasts. Fresh source-only
controls delivered 12/12 for both models under primary extraction.

Thus visible current evidence need not be applied consistently, and a redundant
summary can affect delivered behavior. The evidence identifies model-dependent
presentation effects, not internal attention or trust. No report condition
outperformed the sufficient no-report control.

The reference audit separates the earlier and later evidence. Initial
verification reports expose only briefing expectations, so the report alone
cannot identify the current convention. Later component and target reports
contain both expectations: all 36 conflicting inverse/single records have two
public cases distinguishing the references, 72/72 cases in total. Inverse
reports pass both briefing cases and fail both current cases; single reports
pass one case for each reference and fail full conformance to both. Wrong
delivery in these later conditions therefore occurs despite an available
distinguishing record, not merely because the report lacks current expectations.
This identifies an evaluation boundary, not why an agent failed to use it.

### 5.3 Acceptance information reduces some reference interference

In the policy-component study, inverse recovery under generic report review,
scope-only explanation, acceptance-only policy, and combined policy was
17, 19, 21, and 20 of 24 for DeepSeek, and 0, 2, 12, and 14 for GLM.
Acceptance had a larger local contrast than check-scope explanation. Combined
policies remained below contemporary source-only recovery of 22/24 and 21/24.
This supports testing the acceptance boundary separately from provenance or
scope, rather than automatically adding a full policy bundle.
Correct candidates remained current-correct in 24/24 outputs in every DeepSeek
arm. GLM's source, generic-report, and acceptance-only conditions retained
23/24, 24/24, and 23/24, respectively; no valid output adopted the inverse
mapping. Recovery and correct-output preservation therefore have distinct
failure profiles. However, all twelve correct-candidate tasks have agreeing
briefing/current mappings, while inverse tasks have opposing mappings.
Preservation under agreement does not test whether the policy protects a
correct solution from a conflicting prior.

**Table 3. Target-identifiability outputs.** Each cell reports current /
briefing / invalid counts out of 24 generations on twelve identities, under
primary extraction.

| Model and initial state | Source-only | Report + generic | Report + acceptance |
|---|---:|---:|---:|
| DeepSeek, inverse | 22 / 2 / 0 | 18 / 6 / 0 | 20 / 4 / 0 |
| DeepSeek, single | 23 / 0 / 1 | 24 / 0 / 0 | 23 / 1 / 0 |
| GLM-Flash, inverse | 24 / 0 / 0 | 0 / 21 / 3 | 18 / 3 / 3 |
| GLM-Flash, single | 15 / 0 / 9 | 1 / 4 / 19 | 15 / 0 / 9 |

All 288 calls returned, with 43 length terminations and 56 extraction changes.
Across 144 single-state endpoints, none retained the seed's mixed outputs.
The four complete briefing outputs in GLM's generic-report single condition
therefore differ observably from initial behavior. Two appear under strict
extraction and two under the prospectively defined primary rule. The construction
distinguishes wrong-reference-conforming revision from simple retention.

For GLM single candidates, generic report review reduced current output from
15/24 to 1/24 and produced nineteen length-invalid replies. Acceptance restored
15/24. For inverse candidates, acceptance recovered 18/24, compared with 0/24
generic review and 24/24 source-only. DeepSeek's inverse acceptance advantage was
only +2/24, combining +3 and -1 in the two draws; its single-state contrast was
-1/24. These outcomes provide no model-independent policy benefit.

The prospective interface is material to the endpoint. GLM inverse source,
generic, and acceptance strict-current counts were 11, 0, and 8 of 24;
single-state counts were 10, 0, and 8. Both scoring rules are retained. Primary
results describe delivery under the predefined interface, not a retrospective
repair or a claim about latent calculation ability.

### 5.4 Endpoint gains mix numerical correction and output availability

**Table 4. Acceptance minus generic report review.** Contributions sum to the
current-correct count difference per 24 generations; transport-unknown
contributions are zero. Cohorts remain separate.

| Cohort / state | Model | Numerical net | Invalid-output net | Total net |
|---|---|---:|---:|---:|
| Policy components / inverse | DeepSeek | +4 | 0 | +4 |
| Policy components / inverse | GLM-Flash | +10 | +2 | +12 |
| Target identifiability / inverse | DeepSeek | +2 | 0 | +2 |
| Target identifiability / inverse | GLM-Flash | +15 | +3 | +18 |
| Target identifiability / single | DeepSeek | -1 | 0 | -1 |
| Target identifiability / single | GLM-Flash | +3 | +11 | +14 |

For inverse GLM candidates, most of the acceptance advantage consists of valid
wrong-to-current destination differences. For single candidates, eleven of
fourteen gains are invalid-to-current differences. Against source-only,
single-state acceptance has four invalid-to-current and four current-to-invalid
pairs, tying at 15/24 but changing which outputs succeed.

Hypothetical assignments of invalid length endpoints give net ranges of
[+9,+20] and [+15,+21] for GLM inverse contrasts in the two cohorts, but
[-5,+23] for the single-state contrast. Other categories are fixed. These are
sensitivity assignments, not confidence intervals or observed results at a
larger budget. Numerical contribution does not identify a reasoning mechanism,
and an availability contribution does not measure hidden capability.

### 5.5 Repeated contrasts and consistent delivery are different outcomes

The repeatability audit identifies 36 byte-identical inverse templates and
144 matched cells per cohort, yielding four generations for each identity and
condition. Candidate code, checks, report observations, complete messages, and
request parameters match. Execution time, schedule mixtures, and mutable
backend state do not.

**Table 5. Four-generation stability under primary extraction.** Counts are
identities out of twelve, not success probabilities.

| Model | Source four-current | Generic report four-current | Acceptance four-current | Acceptance gain in both cohorts |
|---|---:|---:|---:|---:|
| DeepSeek | 9/12 | 7/12 | 9/12 | 1/12 |
| GLM-Flash | 10/12 | 0/12 | 2/12 | 7/12 |

GLM acceptance gains are positive in every authored family in both cohorts.
Removing any one family leaves +9 to +11 current outputs of 20 in the component
cohort and +14 to +16 in the target cohort. Nevertheless, acceptance remains
below source-only by 9/24 and 6/24, respectively. The repeated improvement over
a competing report does not make acceptance a dependable replacement for the
simpler record: only two GLM identities deliver the current target in all four
generations, while generic review delivers the briefing mapping in all four
for eight identities.

This audit establishes concentration and observed repeatability within reused
tasks. It does not validate unseen-family transfer or estimate a population
success rate.

### 5.6 Complete-task follow-up: specialization versus reliable delivery

Six additional authored NumPy workloads have complete objectives, the same
correct general starting program and unrestricted legal algorithms. N supplies
no source; L0 supplies source code and a true source success record; Lneutral
adds generic review; L1 adds a specific condition/check/fallback. Every program
is scored on three inputs in each of two regimes. These are separate kernel
development cohorts, not pooled with the convention/reference experiments.

An initial 24-call GLM screen produced both-regime-correct counts N=1, L0=3,
Lneutral=2 and L1=2, with 16 length terminations. A task-independent 12-call
utility calibration selected JSON by observed completion tokens; DeepSeek had
no responses. A frozen 48-call follow-up compared plain and JSON envelopes
on new target inputs from the same six workloads, at the same 8192-token budget.
Plain delivered 12/24 correct programs versus JSON 8/24; there were 24 length
terminations and four transport-unknown responses. Utility calibration therefore
did not establish scientific delivery reliability. Timing remained quarantined.

Within plain, N/L0/Lneutral/L1 correct counts were 2/3/2/5 of six; within JSON,
3/1/1/3. Every correct delivered program passed both regimes. The material
contrasts therefore cannot be interpreted as repair of wrong numerical outputs.
For plain L1-L0, the applicable correct-and-API-avoidance difference was +4:
one difference between two correct programs and three cells without that
comparison. This is descriptive accounting, not a conditional causal effect.

The directly comparable implementation difference was row softmax. L1 skipped
exponentiation for constant rows and retained it for differing rows in the
initial screen and both follow-up envelopes. Correct source-only and generic
review controls still exponentiated constant rows; the follow-up JSON N program
did too. The three target sizes contained 327680 logits. Omitting those public
exponentials does not establish lower total work or time: condition checks also
read and compare the data. Conversely, native distinct-value extraction and
sparse convolution found legal general routes that avoided the designated
generic operations, making the proposed conditions redundant. These local
observations support testing conditional specialization beyond sufficient
context, but not a universal prior benefit or end-to-end EGAB improvement.

A post-hoc mixed-row replay exposes an applicability-granularity limit. Twelve
parent cells were retained; ten available programs passed all 24 new inputs,
while two unavailable responses remained missing. Two of the three L1 programs
used whole-batch guards; one specialized rows independently. With just one
varying row among 8192 rows of 32 elements, whole-batch guards exponentiated all
262144 elements, while the row-local program exponentiated 32. Both remained
correct, but only the latter captured eligible-row omissions on all 20 mixed
inputs. This replay tests existing programs, not the effect of a new local prior.

A prospective 18-call intervention compared source/general code alone (S),
whole-batch scope guidance (B) and local scope guidance (L), with identical
algorithm code. Three related objectives were row softmax, row log-sum-exp and
globally normalized softmax, each with two draws. All-input-correct counts were
2/6, 6/6 and 5/6; correct-and-local-omission counts were 2/6, 0/6 and 5/6.
Five requests terminated at length, with no delivered numerical errors.
All five L-B joint differences compared two correct programs; all three L-S
differences lacked that comparison. On one varying row among 8192, local row
tasks exponentiated 32 rather than 262144 elements. The delivered local global
program exponentiated 8223 elements, retaining one representative per constant
row and the common normalization. Both delivered S programs also specialized
locally. B explicitly prescribed conservative scope, so L-B identifies local
instruction implementation, not added knowledge or superiority to omission of
scope advice. No uninstrumented exponentiation appeared in the correct code.

A further frozen 18-call queue replaced conservative guidance with neutral
review and used three non-exponential batched operations: Euclidean norm,
triangular solve and circular convolution. No external material (N), shared
source/general code plus neutral review (G), and the same code plus local
guidance (L) each delivered 4/6 all-input-correct programs; joint public-operation
counts were 1/6, 0/6 and 4/6. Three of the four L-G differences compared two
correct programs: two norm outputs and one convolution output. However, two
complete L programs failed indexing/broadcasting contracts while G failures
were truncations. A correct N solver used universal backward substitution,
avoiding the designated API without the source condition. This supports local
implementation changes beyond neutral review, not greater overall correctness
or net efficiency; source and generic algorithms were already available.

### 5.7 Real tasks: retrieved documentation and natural candidate states

A separate fixed queue uses sixteen unmodified DS-1000 tasks, four each from
NumPy, Pandas, SciPy and Sklearn. Metadata family keys already used in earlier
repository cohorts are excluded; official references must pass the current
environment. Two Pipeline tasks nevertheless share background text, so distinct
metadata keys do not imply semantic independence. Task-independent installed
API docstrings form 153 cards, truncated to 1800 characters. Visible prompts
rank same-library cards using fixed TF-IDF and an API-token bonus. Before model
calls, the queue freezes no material (N), generic review (G), top-two retrieval
(R) and bottom-two retrieval (M), with a common applicability reminder for R/M.

Sixteen initial GLM-Flash calls produce common candidate states; each task then
receives four separate revisions with identical candidate and public feedback.
No hidden feedback enters generation. Final scoring uses the actual revision,
not a hidden-selected incumbent. The 80 calls complete at an 8192-token ceiling
with strict indentation-preserving extraction and no retries. Initial states
comprise eight correct, one extracted incorrect, four truncated and three
format-invalid outputs. Final pass counts are N=11, G=11, R=10 and M=9 of sixteen.
No initial-correct candidate regresses, and the sole extracted incorrect
candidate is unchanged in all four branches. Every successful recovery starts
from missing compliant output. R-N and R-G each lose one task through truncation;
R-M wins one through compliant formatting. Net correctness differences between
two extracted continuations are zero in all three contrasts.

The material audit exposes absent corpus entries, missed relevant entries and
incomplete retrieved snippets. For minimum-value coordinates, retrieval selects
linear solve instead of the available argwhere; for CountVectorizer, the correct
API is selected but its truncated card omits vocabulary parameter documentation.
These are descriptive construction failures, not identified model mechanisms.
Scoring also needs qualification: task 90 requests all-column equality in prose
but its official reference uses any-column equality; the ODE task strictly
compares a default adaptive grid despite unspecified output time points.
The primary official scores remain unchanged. R revision tokens total 66,254
versus N's 26,573, approximately 2.49 times as many, without higher pass count.
This queue does not support default deployment of this retrieval policy or
establish that adequately targeted priors cannot help. Full evidence and limits
are recorded in `docs/real-prior-transfer-development-result.md`.

### 5.8 Visible constraints: an apparent gain and its scoring boundary

A new cohort separates API documentation (A), mechanically quoted visible
constraints (C), their combination (B), and no material (N). Twelve new DS-1000
tasks receive two initial draws, each shared across four revisions: 120 fixed
GLM-Flash requests. Official final counts are N=16, A=15, C=17 and B=15 of 24;
the first draw yields 8/7/9/7 and the second 8/8/8/8. Initial states include
eleven official passes, two extracted failures and eleven delivery failures.
No extracted initial failure is recovered, and no initial pass regresses.

The only paired difference between extracted continuations is sparse column
normalization in task 800. N uses multiplication by reciprocal norms; A/C/B
use direct division. The official scorer requires bitwise floating equality.
A fixed-code audit finds maximum N-reference error of 1.11e-16; all nine
extracted task-800 outputs are CSR matrices and agree at rtol=atol=1e-12.
Applying that tolerance only in a labelled post-hoc sensitivity yields
N/A/C/B=18/16/18/16; official scores remain fixed. Thus the +1 complete-code
contrast is not evidence of corrected numerical behavior. Other differences
involve truncation. A second audit finds that the task-35 reference concatenates
colour strings under Pandas 3's string dtype, while the visible example asks
for the first colour. Executable references therefore require semantic audit.

This cohort does not validate a constraint-coverage method: C selects paragraphs
by keywords and may repeat most of a prompt; A can still retrieve irrelevant
APIs. It identifies a practical evidence boundary: delivery and reference-level
floating equality can produce apparent prior gains without task-correctness
gains. The result and fixed-code audits are retained separately in
`docs/constraint-coverage-transfer-development-result.md`.

### 5.9 Controlled API-boundary repair with semantic preflight

To ensure repair headroom, five new DS-1000 families receive manually correct
and executable incorrect candidates, two draws each, and four revision arms:
no material (N), same-API introductory docs (G), visible requirement quotes (T),
and targeted public API boundary facts (F). All 80 payloads are frozen before
calls. The proposed sixth task is excluded before calls because its reference
produces population standard deviation whereas its visible example specifies
sample standard deviation. Selected references and correct seeds pass independent
scalar/elementwise semantic probes and unchanged official tests; wrong seeds fail
the probes. Float comparisons use tolerances. Artificial defects and purposeful
selection do not estimate natural error prevalence or independent knowledge transfer.

Incorrect-state semantic passes are N/G/T/F=6/9/8/7 of 10; all arms preserve
10/10 correct candidates. Official and independent scores agree on every final
output. Nine of ten failures concern delivery; one complete N program retains
strict argrelmin instead of the requested non-strict extrema. F-N, F-G and F-T
net differences are +1, -2 and -1, with zero net difference between two extracted
programs. F-N changes sign across draws (-1, +2). A secondary descriptive G-N
audit finds +3, comprising one complete-code repair and two delivery differences;
the single repair cannot establish a general introductory-doc advantage. Thus
prevalidated boundary coverage alone does not demonstrate added repair value.
Full results and provenance are in `docs/api-boundary-repair-development-result.md`.

### 5.10 Task sufficiency and prior compatibility

Four operations cross C/F flattening, row/column min-max scaling, CSR/COO
output, and strict/non-strict local minima with whether the task states its
target convention. N supplies no brief, C supplies the correct convention,
and W supplies the opposite one. Missing+N payloads are identical across
opposite targets; C/W swap across targets. The 96 calls yield:

| Task convention | Brief | Target pass | Opposite-target pass |
|---|---|---:|---:|
| Missing | N | 7/16 | 7/16 |
| Missing | C | 16/16 | 0/16 |
| Missing | W | 0/16 | 16/16 |
| Complete | N | 16/16 | 0/16 |
| Complete | C | 16/16 | 0/16 |
| Complete | W | 16/16 | 0/16 |

With the convention missing, C-N has 9 wins, 0 losses and 7 ties; W-N has
0 wins, 7 losses and 9 ties. Eight C-N wins compare executable outputs and
one involves unavailable code. All seven W-N losses compare executable
outputs, and every W program implements the opposite convention. N has one
other executable behavior and one length termination; the other 95 calls
execute, with no transport failures. Both draws have C=8/8 and W=0/8;
N has 3/8 and 4/8. These are repeated service draws, not independent tasks.

With the convention complete, both contrasts are zero and no output matches
the opposite target. The same brief can therefore supply a missing target
fact, direct an underspecified task to an erroneous target, or leave an explicit
target unchanged. The complete N baseline is at ceiling, and every arm
instructs the model to prioritize the current task; the result cannot establish
a general redundancy null or intrinsic resistance to erroneous advice.
The missing arm is an authored incomplete contract, not a fully specified
benchmark. Full evidence is in
`docs/prior-sufficiency-crossover-development-result.md`.

### 5.11 Real structure/property prediction

A Matbench-derived development task predicts log bulk modulus from structures
with 1,500 training, 256 public-validation and 512 final-test records. It uses
an index-hash within-dataset split, not official folds. Two natural DeepSeek
Flash initial programs are each revised with no material (N), SAB bulk-modulus
background (B), or that background plus descriptor advice (M). Within each
draw, candidate and public feedback are identical; six revisions are frozen
before calls. Actual revisions yield:

| Revision | Draw 0 final MAE | Draw 1 final MAE |
|---|---:|---:|
| N | Unavailable | 0.101599 |
| B | Unavailable | 0.143424 |
| M | 0.089920 | 0.087927 |

Draw 1 starts from a natural constructor error. M lowers MAE by 13.46% relative
to N, but changes both representation and forest settings. Draw 0 loses N/B
to transport disconnections; its initial N already uses Magpie descriptors
and scores 0.085889. Its worse M revision is not a matched prior-harm estimate.

Three-input post-hoc probes expose silent implementation failures: B1's
invalid feature request falls back to 15 zero composition columns, while
M0's neighbor-unpacking error zeros three descriptors. Both programs deliver
predictions, separating executable output from realized method content.
This is one complete numerical comparison, not replicated prior benefit or
causal descriptor attribution. Full results, delivery-attempt accounting and
resource limitations are in `docs/prior-real-science-development-result.md`.

A separate composition-disjoint, fixed-regressor follow-up stops after four
initial length terminations, leaving all 20 material revisions unrun. A frozen
handwritten representation ablation retains 135 columns and gives final MAEs
of 0.088290 with full Magpie/density features, 0.127978 with composition columns
zeroed, 0.104192 with density columns zeroed, and 0.295289 with both zeroed.
These block interventions demonstrate local representation utility while
leaving agent text-transfer contrasts unmeasured. Full records are in
`docs/prior-feature-realization-and-ablation-result.md`.

A targeted repair cohort reused an observed fallback program and a working
program with fixed regression and data controls. It froze no-material,
conceptual, API, check, and combined arms. All five registered gate requests
terminated at the 8,192-token limit before returning code, so 15 continuations
were not run and no material-effect contrast exists. The fallback seed had
2,268/2,268 composition-feature errors and final MAE 0.167590; the working
seed had zero such errors and final MAE 0.092219. A separate constructor-only
intervention lowers the fallback MAE to 0.103548, versus 0.168225 with
same-width zero composition and 0.176724 with shuffled composition rows.
These program interventions motivate feature-realization checks but do not
show that textual API or check material repairs an agent. Details are in
`docs/prior-feature-repair-result.md`.

A new constructor-only JSON cohort completes 24 calls: N/C/A deliver 7/8,
8/8 and 8/8 permitted predictors. All 11 delivered fallback patches use the
same supported constructor and score 0.103548; all 12 working patches preserve
their feature matrix and score 0.092219. The 22 available paired material
quality contrasts are exactly zero; two further pairs involve the same invalid
N data-source expression. No actual error report is supplied in half the cells,
but all tasks identify the editable constructor and warn against zero fallback.
This localized task establishes delivered repair without additional API-recipe
quality, not a general prior null. Details are in
`docs/prior-constructor-patch-result.md`.

A free-position follow-up uses three observed states: a composition fallback,
a neighbor-unpacking fallback, and a working representation. Arms provide no
material, exact diagnostics, an API recipe, or both. Predictor delivery is
N/D/R/DR = 1/0/2/2 for the first state, 2/1/2/1 for the second, and 2/2/1/2
for the working state. In the only complete B1 recipe-versus-none quality
pair, the recipe restores composition features, preserves all 33 structural
columns and reduces MAE from 0.167590 to 0.103548 (38.21%). By contrast, M0
recipe patches restore only three zero neighbor descriptors, preserve the
other 149 columns exactly and raise MAE from 0.088721 to 0.090039 (1.49%).
Complete-helper traces verify the repair; the two recipe draws realize the
same matrix and predictor, not independent quality replications. Correct API
realization and prediction utility therefore differ in this observed case.
Other edits add features, and six responses fail to deliver. One property,
selected states, mixed missingness and one complete factorial prevent general
diagnosis-versus-recipe attribution. Details are in
`docs/prior-diagnosis-recipe-result.md`.

A selection follow-up excludes every composition group in that cohort and
freezes a new 1,500/256/512 split of the same dataset. Both descriptor options
are preimplemented at matched width; the agent chooses inclusion, so this
does not test code repair. Thirty-two valid choices compare no material, API
examples, earlier validation measurements, and both, with four draws and
reversed option labels. All arms retain useful composition features. For
neighbor features, no material and API examples always select inclusion;
measurement arms always select omission, lowering primary final MAE from
0.099366 to 0.098406 (0.97%). Two predefined forest-seed checks retain the
direction, with 1.05% and 0.73% reductions. Full-helper traces show zero caught
exceptions on all 2,268 new structures. All evidence-equipped decisions match
the simple source-validation minimum rule: the benefit concerns supplied
utility evidence, not an advantage of an LLM selector. Two selected blocks,
one dataset and a small gain limit inference. Details are in
`docs/prior-utility-transfer-result.md`.

## 6. Discussion: Selecting and Delivering Useful Material

The strongest positive finding is task-specific information supplementation.
The material resolves a requested convention that the visible task leaves open.
It is more precise than library matching or domain relevance, and its benefit
should not be described as improved scientific reasoning. In the component
experiment, calculation definitions sometimes add value beyond naming the
convention, suggesting that briefs should distinguish **what quantity is
requested** from **how it is computed**.

The crossover tests this distinction within the same operations: correct
supplementation resolves a missing convention, while erroneous supplementation
systematically delivers the opposite target. Explicit current-task facts
prevail in all observed complete cells under the shared priority instruction.
For EGAB, this motivates selecting material by the decision-relevant fact
absent from the current record and checking its accuracy, rather than by
topical similarity alone. The experiment does not validate such a selector,
estimate missing-fact prevalence, or show that reminders and specialization
cannot help sufficiently specified tasks.

The reference audit sharpens that finding. More checks of the briefing cannot
resolve an unavailable convention. Once the current record and distinguishing
expectations are visible, the task is informationally different: acceptance
text may help apply a specified target, but does not make an unavailable target
known. Numerical truth, target authority, and successful use are separate
properties. Their confusion can make a report look informative while it
interferes with a sufficient record.

These cases yield an actionable selection rule for EGAB. If the target is
unspecified, supply its convention before adding checks. If the convention is
specified but its implementation is incomplete, supply the missing definition
or intermediate. If the target and calculation are already explicit, compare
any report or acceptance policy with that sufficient record. Let C be the
current-correct count, S the no-report condition, R generic report review, and
A the same report with acceptance. The exact accounting identity is:

```text
C(A) - C(S) = [C(A) - C(R)] + [C(R) - C(S)]
```

The first term is mitigation relative to the report; only the left-hand side
measures improvement over the sufficient comparator. For GLM inverse outputs,
the component counts give -9 = +12 - 21, and the target counts -6 = +18 - 24;
single-state outputs give 0 = +14 - 14, all per 24 generations. These are
separate-cohort descriptive identities, not mediation estimates. They show
why a large acceptance benefit need not justify adding the report. A deployment
argument would also need to establish the report's value for information not
already present; these studies deliberately do not test that benefit.

Earlier boundary diagnostics reinforce the need for this narrower framing.
On the retained 68-task EGAB coding cohort, evidence-equivalent prose and
structured material tied at the budgeted endpoint; a richer comparison had one
loss for structure and no wins. A 48-task fixed-budget expansion found no stable
library-matched benefit, while wrapper replay and length termination changed
interpretations. These motivate content and interface controls, but do not
prove that structure is universally useless. Their full histories are retained
in the analysis artifacts rather than expanded into separate main-text studies.

For subsequent agent evaluations, correctness should be compared with a
sufficient no-report condition, and both initially correct and incorrect
candidates should be covered. Destination, invalid output, budget, and repeated
delivery should be reported separately. Where an initial candidate coincides
with a competing reference, a second candidate compatible with neither
complete target is needed to identify observable redirection. Internal trust
or anchoring claims would require additional evidence beyond these endpoints.

Complete-task kernel results suggest a different potential material function:
identifying when an existing correct route can omit unnecessary generic work.
Such advice must compete with native specialization and universally efficient
algorithms. A condition check, fallback and extra generation all carry cost;
fewer public API calls alone cannot establish that their net value is positive.

Applicability scope also matters. In a row-separable computation with independent
unit eligibility probability q, an all-n-unit guard captures an expected q**n
fraction of elementwise omission opportunities, whereas local substitution
captures q. This is analytical accounting, not a fitted deployment estimate.
Local checks must authorize compositional replacements; coupled computations
do not inherit this property. A candidate brief should therefore identify the
unit of applicability as well as the check, substitution and fallback.
Global softmax illustrates why the permitted replacement object also matters:
local weights can be substituted while the final normalization remains global.
The intervention supplied that representation in every arm; its discovery and
net value beyond neutral material remain unestablished.

The non-exponential neutral comparison adds a practical failure boundary:
correct applicability checks can still lead to invalid batching and reassembly.
Material should specify the composition contract as well as the shortcut, and
mixed-input evaluation must retain such failures. Three correct-program
implementation differences coexist with no improvement in total correct counts.

## 7. Limitations

The six families are authored calculations, the codebooks are constructed, and
sources deliberately resolve their conventions. Imposed errors and truthful
constructed reports do not measure natural error prevalence, retrieval quality,
or real-source reliability. Reusing families across sequential studies limits
generalization; the two models and mutable service aliases do not supply an
immutable backend replication.

Eight probes distinguish output categories but do not establish all-input
equivalence. Candidate-state comparisons bundle code and report differences.
In addition, correct candidates face agreeing references and inverse candidates
face conflict, so candidate correctness and reference agreement are not crossed.
All audited conflict reports distinguish the targets; there is no matched
non-discriminating-report condition to estimate discriminability's causal effect.
Most early cells have one generation, later cells two; four-generation stability
remains descriptive. Separate calls have unshared API randomness, and family
deletion is arithmetic sensitivity rather than external validation. We report
counts without significance tests or population claims.

Extraction and output budget materially affect conclusions. The post-hoc
verification replay remains distinct from frozen strict scores; later primary
extraction was specified before calls. Length failures cannot be treated as
successful calculations without a new execution. Paired accounting identifies
observed output categories, not causal mediators. These limits are especially
important for GLM single-state acceptance.

Finally, the experiments concern bounded generation and revision, not
long-horizon autonomous agent behavior. They do not test a deployed EGAB
controller, a generally effective retrieval policy, or contradiction-driven
retirement. The framework offers hypotheses and diagnostics whose usefulness
must be tested in those settings.

The kernel follow-up reuses six authored workloads with new inputs and one
generation per material/envelope cell. Multiple input sizes are not independent
tasks. Public API traces miss equivalent inline computation, returned storage
is not peak memory, and timing gates failed. JSON bundles an output instruction
with an API field. Calibration utility performance and mutable service aliases
cannot establish reliable scientific delivery or cross-model replication.
The mixed-row audit selects one workload after inspecting positive outputs;
its probes are not new generations and do not identify a granularity-text effect.
The later scope intervention uses three closely related objectives, one model
and two draws. It bundles wording, scope and token cost; the conservative arm
explicitly requests whole-input gating. Local output differences do not establish
superiority over native specialization, stable delivery or efficiency gains.
The non-exponential follow-up has three authored tasks and two draws; designated
API counts miss equivalent inline work and native alternative algorithms. Its
neutral/local modules bundle specificity, scope and composition instructions.

The sufficiency crossover reuses four DS-1000-derived operations as authored
contracts, not original benchmark questions or unseen families. The missing
surface deliberately withholds a fact needed to identify the scored target;
its gains are target-agreement diagnostics, not natural error-repair rates.
One model, two unseeded draws and finite probes limit replication and coverage.
Erroneous briefs are constructed, and convention content, length and wording
are not independently varied. All complete-task controls pass, limiting
headroom, while the shared task-priority instruction qualifies conflict
resistance. Observable opposite-target programs do not identify internal
trust, attention or anchoring.

The scientific development screen adds one property task and only one complete
N/B/M numerical comparison; two controls disconnect in the other state.
Representations, forest settings and material lengths vary together. The
within-dataset split is not an official Matbench evaluation. Featurizer defaults
remain at 96 jobs in programs using batch featurization despite single-thread
environment settings; single-core compliance and equal compute are unverified.
Three-input feature probes diagnose saved code without rescoring or establishing
causal mediation. The local gain does not establish EGAB efficacy.
The later composition-disjoint ablation reuses one source and one seed;
zero masks alter available forest split candidates, and density descriptors
also contain composition-dependent quantities. Its pipeline gains do not
identify textual-prior effects, and exact composition separation does not
establish prototype or domain separation.
The targeted repair cohort adds a delivery boundary: all five gate revisions
were length-terminated under GLM with the disabled-thinking flag, so its unrun
arms cannot support a material null or benefit. Service output budget, not
feature quality, is the observed endpoint for that cohort.

## 8. Conclusion

Useful prior material can specify an unresolved task convention and the
calculation needed to implement it. Topical advice alone did not resolve the
constructed information deficit. In the within-operation crossover, correct
briefs raise missing-convention agreement from 7/16 to 16/16, while erroneous
briefs produce 16/16 opposite-target programs. All materials pass 16/16 when
the convention is explicit under the common task-priority instruction, with
a ceiling baseline. This makes the supplied fact and its compatibility with
the current task concrete evaluation targets, not a universal necessity claim.
Verification must also identify the current target: checks of a competing
briefing can pass while the task remains wrong.

A current-task acceptance rule reduced report interference in some GLM
conditions, but its advantage depended on candidate state and delivery.
Repeated local gains coexisted with inconsistent output and a worse sufficient
no-report baseline. A reference audit further separates unavailable information
from public conflict that remains misapplied, while showing that preservation
under agreeing references does not establish safety under conflict. These
diagnostics give EGAB a concrete evaluation target: resolve the identified
information or application gap, then demonstrate net benefit over the
sufficient record with reliable delivery.

### Data and Analysis Availability

Frozen protocols, raw records, and source hashes remain in the repository.
The principal result reports are in `paper/analysis/results/`:

- `hidden_prior_analysis.md` and `prior_information_factorial_analysis.md`.
- `prior_verification_interface_analysis.md` and
  `prior_reference_salience_analysis.md`.
- `prior_reference_components_analysis.md` and
  `prior_target_identifiability_analysis.md`.
- `prior_delivery_decomposition.json` and
  `prior_reference_repeatability.json`.
- `reference_discriminability_audit.json` and its per-task CSV.
- `prior_operation_transfer_raw/analysis.md` and
  `prior_delivery_envelope_raw/analysis.md`.
- `prior_code_delivery_calibration_raw/analysis.md`.
- `prior_condition_granularity_raw/analysis.md`.
- `prior_granularity_intervention_raw/analysis.md`.
- `prior_local_neutral_raw/analysis.md`.
- `prior_sufficiency_crossover_raw/analysis.json`, `completion_audit.json`,
  `local_audit.json` and the frozen manifest and request records.
- `prior_real_science_deepseek_raw/analysis.json`, `completion_audit.json`,
  `provenance_and_feature_audit.json` and the frozen manifests, programs and
  prediction files; the preceding delivery attempts remain separate.
- `prior_feature_realization_raw/` preserves the registered initial delivery
  stop; `prior_representation_ablation_raw/` preserves the separate fixed-block
  masks and three new fits. These are separate evidence sources.
- `prior_feature_repair_raw/` preserves the five-call gate stop, adapted seed
  diagnostics and shared-state manifests; no revision quality scores exist.
- `prior_natural_feature_intervention_raw/` preserves the separate constructor
  correction, same-width controls, split-wise permutation and three new fits.
- `prior_constructor_patch_raw/` preserves 24 frozen JSON requests, permitted
  patches, exact-code evaluation cache and the separate delivery/context audits.
- `prior_diagnosis_recipe_raw/` preserves 24 free-position diagnostic/recipe
  requests, three states and feature/prediction audits. Its
  `realization_and_case_audit.json` adds complete-helper traces and matrix
  checks that correct isolated-probe artifacts without changing primary scores.
- `prior_utility_transfer_raw/` preserves a cohort excluding the preceding
  composition groups, twelve fixed predictors, 32 choice requests, source-only
  validation materials and the independent selection/transfer audit.

The claim ledger preserves the full analysis history, including studies omitted
from this compact manuscript. The `prior_material_evidence_summary.csv` index
provides study-level claim boundaries; it is not a pooled estimator.

## References

1. Lewis et al. (2020). *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*. https://arxiv.org/abs/2005.11401
2. Yao et al. (2023). *ReAct: Synergizing Reasoning and Acting in Language Models*. https://arxiv.org/abs/2210.03629
3. Shinn et al. (2023). *Reflexion: Language Agents with Verbal Reinforcement Learning*. https://arxiv.org/abs/2303.11366
4. Madaan et al. (2023). *Self-Refine: Iterative Refinement with Self-Feedback*. https://arxiv.org/abs/2303.17651
5. Packer et al. (2023). *MemGPT: Towards LLMs as Operating Systems*. https://arxiv.org/abs/2310.08560
6. Gao et al. (2023). *RARR: Researching and Revising What Language Models Say, Using Language Models*. https://arxiv.org/abs/2210.08726
7. Goddard et al. (2012). *Automation bias: a systematic review of frequency, effect mediators, and mitigators*. https://doi.org/10.1136/amiajnl-2011-000089
8. Lyell and Coiera (2017). *Automation bias and verification complexity: a systematic review*. https://doi.org/10.1093/jamia/ocw105
9. Gou et al. (2023). *CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing*. https://arxiv.org/abs/2305.11738
10. Huang et al. (2023). *Large Language Models Cannot Self-Correct Reasoning Yet*. https://arxiv.org/abs/2310.01798
11. Liu et al. (2023). *Lost in the Middle: How Language Models Use Long Contexts*. https://arxiv.org/abs/2307.03172
12. Wang et al. (2023). *Voyager: An Open-Ended Embodied Agent with Large Language Models*. https://arxiv.org/abs/2305.16291
13. Bailey et al. (2023). *A meta-analysis of the weight of advice in decision-making*. https://doi.org/10.1007/s12144-022-03573-2
14. Vaccaro et al. (2024). *When combinations of humans and AI are useful: A systematic review and meta-analysis*. https://doi.org/10.1038/s41562-024-02024-1
15. Vasconcelos et al. (2023). *Explanations Can Reduce Overreliance on AI Systems During Decision-Making*. https://doi.org/10.1145/3579605

