# When Does Prior Material Help an Agent?

## Decision-policy transfer, endpoint utility, and failure boundaries

### Abstract

We introduce Prior Utility Audit (PUA), a three-gate protocol with four
observable conditions that tests whether prior material closes an identifiable information gap, changes an auditable
decision, and improves a declared endpoint. The audit reports planned-request
policy loss separately from quality among common-valid artifacts; pre-specified
validity rules do not remove selection by treatment-dependent delivery. In a
multi-target transfer study
covering four source and twelve target regression datasets, full source
comparisons changed DeepSeek's first histogram proposal from 17/48 to 48/48
episodes and produced a small finite-corpus endpoint contrast (normalized-MAE
F-N = -0.003561; 5 wins, 5 ties, 2 losses). A fixed no-report forest/SVR rule
nevertheless reached 0.300441, better than the full-report agent at 0.302568.
Thus source material changed search policy without establishing a general agent
gain. Four diagnostic cohorts and one supplementary condition-transfer cohort
explain the boundary: complete mapping plus
formulas repairs an omitted convention; conditional advice mainly prevents an
inapplicable recommendation; a boundary label without a named bottleneck is
inert; and a truthful report about a competing convention can redirect a
sufficient current candidate. A 480-cell condition-transfer cohort shows that
positive correctness differences track delivery, without an observed increase
in correctness among valid programs. A registration-ready Matbench-derived
replication has equal 2/4 revision delivery rates but different valid draws and
only one common-valid draw. Its M-N common-valid contrast is zero, while an
explicit shared-failure-cost policy contrast is -0.000072 MAE-equivalent loss.
Neither identifies a general scientific gain. The evidence identifies when
prior material has decision leverage and when an apparent gain is target fit,
delivery, or harm prevention. It does not establish a universal briefing format,
an internal anchoring mechanism, or a general EGAB improvement.

**Keywords:** language-model agents, prior material, task specification,
decision boundaries, verification, evidence-guided briefing

## 1. Introduction

Agents increasingly receive material before acting: repository instructions,
retrieved documents, prior trajectories, API examples, method notes, and
reports from another run. A common evaluation asks whether the material raises
final task accuracy. That endpoint is necessary but underspecified. A brief may
change the target the agent attempts, the route it takes, the validity of the
returned artifact, or the method it selects. These changes can point in
opposite directions. A correct convention can rescue an omitted task fact; a
correct report can pull a candidate toward a competing convention; an API repair
can produce valid features that hurt prediction; a historical winner can fail
on a new population.

This paper asks a more operational question: **what kind of prior information
changes the next decision in a way that improves the current task?** We use
“prior material” for information supplied before a decision that may change the
agent's legal action while preserving alternatives. Feedback after an action is
an update channel and is analyzed separately when it is present. The distinction
matters because a public check can repair a bad first action without making the
initial prior useful, while a long document can be available without changing
an action at all.

Our central organizing hypothesis is a four-step chain:

```text
prior gap -> decision leverage -> executable check -> reversible update
```

A **prior gap** is a task-relevant fact that the current context and default
behavior do not reliably recover. **Decision leverage** means that the fact
changes a consequential next action. An **executable check** exposes a public
observation that separates alternatives. A **reversible update** says what to do
when the check disagrees. The chain is a design hypothesis, not a claim that all
four links are necessary or sufficient. It gives a concrete way to construct
and audit material instead of treating document structure as the treatment.

We make one methodological contribution and validate it with five bounded
evidence patterns.

1. We introduce **Prior Utility Audit (PUA)**, a registration-ready audit contract
   with three decision gates (gap, leverage, and utility) and four observable
   conditions (target fit, decision leverage, executable discrimination, and
   endpoint accounting). Each gate has a
   required observation, a matched control, and a declared denominator. A prior
   that fails a gate is assigned a diagnostic label rather than being counted
   as a weak utility win.
2. We instantiate PUA with a multi-target transfer result: source comparisons alter search
   concentration, but their modest endpoint gain does not beat a fixed
   same-budget rule.
3. We use a factorial target-information study showing that mapping and
   formula information are complementary under an omitted convention, while
   wrong information reliably produces the competing computation.
4. We use conditional and open-ended prior descriptions to test the PUA
   predictions that conditional advice mainly prevents harmful route following,
   while a boundary label without a named bottleneck is inert in the tested cohort.
5. We audit competing reports and endpoint realization. Truthful reports can
   redirect a sufficient current candidate; the continuous-endpoint replication
   exposes a delivery bottleneck and does not reproduce the earlier isolated gain.
   A separate multi-library code-agent stress test shows that parser replay and
   output ceilings can reverse a nominal material contrast, motivating an
   interface-equivalence gate.

The five evidence patterns are not five independent efficacy claims. They are
deliberately chosen falsification cases for the same audit contract: target
repair, policy redirection, harm prevention, misfit, and realization failure.
This lets a null endpoint sharpen the protocol instead of disappearing into an
average treatment effect.

The result is deliberately narrower than a claim that EGAB improves autonomous
research. The experiments are controlled probes of information use. They tell
us which prior designs deserve further testing and which apparent gains are
actually protection against a bad recommendation. In particular, the present
cohorts do not identify whether preserving an applicability condition from a
real source experience improves transfer; that is a distinct prospective test,
not a result implied by the delivery-oriented condition-transfer replay.

Taken together, the evidence supports a stricter operational criterion for an
effective prior. It must satisfy four observable conditions: **target fit** (it
addresses an unresolved fact for the current task), **decision leverage** (it
changes a consequential legal choice), **executable discrimination** (the
choice has a public check and a declared reversible update), and **endpoint
accounting** (planned-request policy loss and common-valid quality are reported
separately after delivery and same-information controls). A prior that improves
delivery can be operationally useful without evidence of better scientific
method selection. Conversely, a gain among valid artifacts can coexist with
worse planned-request utility. These distinctions are a bounded, falsifiable
synthesis of the cohorts, not a
necessary-and-sufficient causal law or a universal selector.

## 2. Related work

Retrieval-augmented generation gives language models access to external
knowledge [1], while ReAct [2] and Reflexion [3] connect information with
acting and subsequent revision. ExpeL [4] and Agent Workflow Memory [5]
transfer successful experiences or workflows. DS-Agent [6] combines case-based
retrieval with execution feedback in data-science tasks. These systems establish
that external material and experience can be useful; they do not make truth,
relevance, or format interchangeable.

Self-Refine [7] and CRITIC [8] study iterative feedback, and work on failed
self-correction [9] shows why external checks may matter. RARR [10] separates
attribution from factual support. Our revision audit makes a related
separation: a report can be truthful about the convention it evaluates and
still be wrong for the current target. MemGPT [11] and Lost in the Middle [12]
show that context management and placement affect use. We hold placement and
interface contracts fixed in the main contrasts and focus on the decision role
of the supplied material.

The notion of a prior gap also connects to coding-agent context studies. Memory
Transfer Learning [13] reports domain-mismatched anchoring and false validation
confidence, while AGENTS.md evaluation [14] studies repository context and
inference cost. Those studies motivate our failure categories, but our claims
are finite, task-local endpoint observations rather than a measurement of
internal attention or trust. The scientific examples use authored operations
and fixed datasets, including Matbench [15], and the sensor studies from the
long development sequence are retained only as external stress tests in the
supplement.

Our distinction from these lines of work is an evaluation object rather than a
new memory store or retrieval algorithm. Existing systems usually ask whether
extra context, a remembered workflow, or feedback improves a task score. We ask
which link between a supplied record and that score is actually supported:

| Prior role | Required observation | Failure that a final score alone hides |
|---|---|---|
| Target specification | The requested convention is identified | A truthful report is about the wrong convention |
| Route discriminator | The material changes a legal next action | The brief changes wording but not search policy |
| Realization and delivery | The intended operation yields a valid artifact | An apparent gain is caused by missing or malformed output |
| Recovery | A public check triggers a reversible pivot | Separate calls are mistaken for within-run correction |
| Endpoint utility | The valid artifact improves an independent target | A first-action or source win is promoted to task utility |

This decomposition is the paper's methodological contribution. It is compatible
with retrieval, workflow memory, and tool-using agents, but it does not claim
that those systems implement the proposed audit fields. The experiments below
test the fields as distinct observables and report where the chain breaks.

The statistical distinction between delivered-artifact quality and policy value
is grounded in principal stratification [16]. Conditioning on a posttreatment
variable can compare different groups even under randomized assignment. Our
contribution is its operational application to prior audits and saved agent
artifacts, not a new theorem about selection bias.

### 2.1.1 Falsifiable propositions

The audit contract yields three propositions that are narrower than a claim
about model internals. **P1 (fit and headroom):** a prior should have its
largest observable value when the task contains a live route choice and the
no-material policy has measurable headroom; topical context should be inert at
a ceiling. The open-prior and applicable field-ablation cells are local ceiling
checks for this proposition, not a population estimate. **P2 (discrimination):**
actionable material that names an applicability condition, a rival route, and a
public discriminator should change the recorded action more often than
descriptive material of comparable role, while retaining a reversible update.
The closed-menu and competing-report cohorts test pieces of this claim, but
their bundled fields and separate calls prevent a single-field causal estimate.
**P3 (non-monotonic context):** adding material can reduce net utility when
verification, interface, or output costs dominate its information value. The
same-budget deterministic control, length/extraction records, and parser replay
are falsification checks for this proposition; they do not establish a general
context-length law.

These propositions define what a future independent-task study must measure:
headroom before treatment, the legal action and discriminator during execution,
and endpoint value after common-valid delivery. The present paper reports them
as scoped hypotheses and boundary evidence, not as confirmed universal laws.

### 2.1 A minimal audit protocol

The decomposition is intended to be falsifiable, not merely descriptive. Before
collecting model outputs, an evaluation should freeze the target convention, the
legal action set, the public check, and the endpoint scorer. The prior arm then
has to specify which field it changes. The smallest identifiable comparison is
the following:

| Stage | Frozen contrast | Primary record | Claim licensed if the contrast is positive |
|---|---|---|---|
| Target | No material versus counterbalanced target specification | Target agreement under the planned denominator | The material supplies a missing target fact |
| Route | Same target, with versus without a route discriminator | First legal action and candidate coverage | The material changes search policy |
| Interface and realization | Same route under an equivalent output contract, with versus without implementation detail | Raw response, parser result, executed operation, and contract validity | The material improves realization or delivery rather than parser compatibility |
| Utility | Complete planned requests and their common-valid subset under an independent holdout | Declared failure-cost policy loss and paired artifact quality | Operational value and scientific quality are distinguished |
| Recovery | One trajectory with an executed check and predeclared fallback | Check result, pivot, cost, and final endpoint | The material supports defeasible correction |

The primary estimand is stage-specific rather than a pooled treatment effect.
For stage (j), let (Z_j) be its recorded success indicator and let
(\Delta_j=E[Z_j\mid P=1]-E[Z_j\mid P=0]) within the frozen matched task
set. Scientific artifact quality requires an evaluable endpoint; failures remain
in the planned denominator for operational policy value. An upstream contrast
can establish delivery support without establishing better scientific method
selection. A valid response, a changed first action, or an unpaired best
artifact is therefore insufficient for a scientific-quality claim.

Task eligibility must be defined from pre-intervention inputs or an independent
baseline screen, rather than from the agent's treatment response. G1 and G2
remain diagnostic observations; passing them is not a reason to remove requests
from the primary endpoint denominator. In particular, fixing a validity rule
before scoring does not fix which outputs satisfy it.

The conditional utility estimand among delivered artifacts is descriptive.
If validity V depends on the prior, the arm-specific contrast compares
different survivor sets. A causal always-valid effect would instead concern
units with V(1)=V(0)=1 [16]. In this computational study we can report the exact
common-valid set of two saved arm outputs, but separate service generations
with a shared draw label do not identify a treatment-invariant principal
stratum. Even equal delivery rates do not establish equal membership.
A small common-valid denominator therefore yields `utility-unresolved` for
scientific-quality inference; a large one does not by itself identify a causal
method-selection effect.

For a declared operational failure cost c, define each request's policy loss
as its scientific loss Y if an evaluable artifact is delivered, and c
otherwise. Let S be the sum of observed valid losses and m the number of
requests without a delivered endpoint. On the complete planned set of n matched
requests, the descriptive policy contrast is

`Delta_all(c) = (S_P - S_N)/n + (m_P - m_N)c/n`.

This is a different endpoint from scientific quality. Assigning c states the
cost of an undelivered result, not an imputed MAE for a nonexistent predictor.
Both the failure-cost rule and its primary value must be fixed prospectively;
our frozen-cohort sensitivity calculation is retrospective. The report retains
all four validity partitions (both valid, prior-only valid, baseline-only
valid, neither valid), common-valid quality, and policy-loss sensitivity.
Raw MAE is unbounded and invalid outputs have no scientific endpoint, so no
finite assumption-free scientific-loss bound follows from the current records.
Supplement S1.3 gives the exact decomposition and a constructed counterexample
showing why equal delivery and a common-valid quality gain are insufficient.

Evidence-level independence is a separate admission rule. Repeated calls,
different directions within one participant pair, overlapping windows, and
artificial perturbations can increase measurement precision, but they do not
create new scientific task families. A cross-domain result counts as an
independent validation only when its inputs, target population, split, and
evaluator are frozen independently of the original cohort. Request count is
therefore reported as execution volume, never as a substitute for task-family
replication.

The protocol also requires four controls: a no-material arm with the same
interface and budget, a parser replay on the exact saved response whenever
wrappers or extraction rules can affect execution, a same-information deterministic rule whenever the prior
contains a reproducible ranking, and a wrong-target or misfit control whenever
target alignment is part of the hypothesis. These controls do not prove
internal mechanisms. They identify whether a gain comes from missing
information, route selection, interface compatibility, delivery, or a simpler
policy. The experiments in this paper instantiate these fields at different
stages; the continuous endpoint cohort reaches the utility gate only once,
which is why its result is reported as a replication boundary rather than a
positive method effect. A separate multi-library code-agent stress test shows
that parser replay can reverse some contrasts, so end-to-end pass rates without
this gate cannot isolate the value of the supplied knowledge.

## 3. Decision-boundary fit

### 3.1 Four distinct endpoints

Let (s) denote the current task state and (P) a prior intervention. The
agent has a distribution (p_0(a\mid s)) over legal first actions without the
material and (p_P(a\mid s)) after receiving it. If (u(a,s)) is downstream
utility under a fixed budget, an early value contrast is

\[
V_{early}(P)=E_s\left[\sum_a (p_P(a\mid s)-p_0(a\mid s))u(a,s)\right].
\]

This is an estimand, not a fitted model in our study. A report that changes an
explanation but not an action has no measured early value. A finite-budget
contrast also contains recovery and cost:

\[
V_{budget}=V_{early}+V_{recovery}-C_{context}-C_{lockin}.
\]

This early-value expression locates decision leverage, but it does not say
whether the proposed route was implemented or whether an artifact was
delivered. We therefore model a scored attempt with three indicators:

\\[
T=\\mathbf{1}\\{\\text{the requested target or convention is followed}\\},
\\quad R=\\mathbf{1}\\{\\text{the intended operation is realized}\\},
\\quad D=\\mathbf{1}\\{\\text{an evaluable artifact is delivered}\\}.
\\]

For a target-valid attempt, realization and delivery are reported as

\\[
A_R(P)=\\Pr(R=1\\mid T=1,P),\\qquad
A_D(P)=\\Pr(D=1\\mid T=1,R=1,P),
\\]

and endpoint utility is reported as

\\[
U(P)=\\mathbb{E}[Y\\mid T=1,R=1,D=1,P].
\\]

The planned-denominator joint rate \\(\\Pr(T=R=D=1\\mid P)\\) is retained as
well. This conditioning is descriptive rather than a reason to discard failed
attempts: invalid, empty, length-terminated, and extraction-changed records
remain in the planned denominator, while the conditional rates identify where
the loss occurred. A prior can raise delivery while leaving \\(U\\) unchanged,
or improve \\(U\\) among valid artifacts while reducing the joint rate. Treating
those outcomes as one accuracy number hides the decision that the material
actually changed.

**Target agreement** asks whether the output follows the requested convention,
objective, or acceptance rule. The hidden-prior factorial uses paired codebooks
whose successful outputs are incompatible. Without the omitted convention, a
fixed deterministic output cannot pass both codebooks; this is an information
boundary, not a claim about model knowledge.

**Implementation realization** asks whether a recommended operation is actually
implemented with the required semantics and return contract. Mentioning an API
or formula is not enough. A valid feature extractor may still be a poor
predictor, and a parser repair may change only delivery.

**Delivery** records whether an evaluable artifact is returned. Invalid JSON,
empty bodies, extraction changes, length termination, and transport unknowns
remain in planned denominators. An invalid-to-valid contrast is not evidence
of improved scientific reasoning.

**Endpoint utility** is the final task metric: prediction error, classification
score, or another registered objective. It is measured after the agent's
choice, with target feedback and fitting budgets held fixed where possible.

The framework makes four falsifiable predictions. (H1) When a task fact is
missing and two legal conventions are incompatible, a complete discriminator
should improve target agreement over no material, while wrong material should
move outputs toward the competing convention. (H2) When a supplied route is
inapplicable, a conditional alternative should recover performance relative to
unqualified advice; it need not beat a competent no-material policy. (H3) A
boundary label that names neither the unresolved choice nor the separating
observation should be indistinguishable from topical context once headroom is
controlled. (H4) On a continuous endpoint, a utility contrast is interpretable
descriptively on common-valid draws, alongside complete planned-request policy
loss; neither survivor conditioning nor an unpaired best artifact identifies a
causal method effect. The four cohorts below are
diagnostic tests of these predictions, with the registration-ready scientific cohort
providing the strictest test of H4.

### 3.2 The decision discriminator

A prior is a decision discriminator when it has three observable properties.
First, it points to a current unresolved choice rather than a generic topic.
Second, it distinguishes at least two legal alternatives, including when the
recommended route should not be used. Third, it specifies an observation or
update that permits revision. A compact example is:

> If the input has property (x), use route (a) because it preserves
> contract (y); otherwise retain route (b), and switch back if public check
> (z) fails.

This definition predicts two different benefits. In an information-deficit
regime, a discriminator can add missing target information. In an advice-harm
regime, it can preserve the native policy when an injected route is
inapplicable. It also predicts a null result when the current bottleneck is
elsewhere: a topical description or a boundary label without a named
alternative should not help merely because it is structured.

The chain does not imply that checks must be executed by the host. In our field
ablation the check and update text are cumulative and not separately executed;
the data can test boundary advice against unqualified advice, but cannot
identify a causal check effect. Likewise, a report may be truthful and still
be misaligned with the current target. Truth and fit are separate attributes.

![Figure 1. Decision-boundary fit requires a live unresolved choice, a route discriminator, a public check, and a reversible update. Dashed paths mark two observed failure boundaries: target misfit and unexecuted recovery.](figures/decision_boundary_framework.svg)

### 3.3 EGAB as an audit surface

Under this account, EGAB is best viewed as a compiler and audit surface for
decision-relevant evidence. A brief should state the target, the alternatives,
the condition selecting a route, the public check, and the fallback. The format
may be prose, a table, or a policy file. Format can improve visibility, but it
cannot manufacture a missing decision boundary or reliable feedback. The
appropriate baseline is therefore a sufficient no-material record under the
same task and output budget, plus a same-information policy when a deterministic
rule is available.

The endpoint decomposition yields a compact failure taxonomy:

| Failure gap | Observable signature | Interpretation | Main diagnostic |
|---|---|---|---|
| Target gap | \(T=0\) with a legal alternative available | The material changes which convention is being pursued | Information-deficit factorial; competing reports |
| Realization gap | \(T=1, R=0\) | The agent accepts the target but does not implement the required operation | Scientific replication execution audit |
| Delivery gap | \(R=1, D=0\) | The intended artifact is not evaluable under the interface contract | Length, parser, and transport records |
| Utility gap | \(T=R=D=1\) but \(Y\) does not improve | The method is realized and delivered, yet the endpoint does not benefit | Common-valid continuous endpoint |
| Recovery gap | First attempt fails and no public check produces a valid pivot | The brief names a route but does not make revision operational | Closed-menu and revision audits |

The categories are sequential for interpretation, not a claim that the agent
internally experiences them in this order. They specify which additional
observation is needed before a stronger claim is licensed.

## 4. Experimental design

We use one multi-target transfer study, four frozen diagnostic cohorts, one
supplementary condition-transfer cohort, and one
registration-ready continuous-endpoint replication. All model calls had already
completed; the analyses below read saved requests and responses. No candidate
execution, refitting, or new API call is performed by the reconstruction script.

The evidence has three levels, which are kept separate throughout. The
multi-target transfer is the main cross-task endpoint study because it compares
policy choice with a target holdout and a same-information deterministic rule.
The information, closed-menu, open-prior, and competing-report cohorts are
mechanism diagnostics: they identify target repair, harm prevention, null
leverage, and target misfit, but use authored task families and are not pooled
efficacy estimates. The condition-transfer replay, code-agent stress test, and
continuous scientific replication are boundary checks for delivery,
realization, and interface equivalence. They can weaken an endpoint claim, but
they do not create independent scientific task families. Candidate benchmarks
that fail the asset or evaluator admission gate are reported only as stopped
admission audits.

| Evidence level | Included material | Claim licensed |
|---|---|---|
| Cross-task endpoint | Four source and twelve target regression datasets; deterministic same-information control | Finite-corpus policy-transfer and endpoint contrast |
| Mechanism diagnosis | Information-deficit, closed-menu, open-prior, competing-report cohorts | Local target-fit, leverage, harm, and misfit boundaries |
| Boundary/admission | Condition-transfer replay, parser stress test, one continuous task, stopped benchmark audits | Delivery/realization limits and requirements for independent validation |

Request count is therefore reported as execution volume, not as the number of
independent scientific tasks.

### 4.1 Multi-target source-to-target transfer

The primary study uses four source and twelve target regression datasets. The
agent receives a ridge baseline, exactly two candidate-validation opportunities,
and a fixed registry of ridge, RBF-SVR, random forest, ExtraTrees, and histogram
gradient boosting pipelines. Material is absent (N), a source winner only (W),
or the full source comparison (F). Two target splits and two service draws are
retained per target. Target feedback, preprocessing, candidate definitions,
parsing rules, and budgets are fixed before calls. The endpoint is target MAE
normalized by the training-target standard deviation; policy change is measured
by first proposal and evaluated candidate coverage. The forest/SVR rule is a
same-budget no-report control frozen before endpoint comparison.

### 4.2 Information-deficit factorial

The task contains an operation whose target convention is omitted from the
prompt. Two codebooks swap the meaning of two outputs. Material arms are:
`none`, `mapping only`, `formulas only`, and `both`. Each model has 12 primary
requests per arm (96 total), with a separate 144-call hidden-prior cohort used
for calibration and wrong-material diagnostics. We score correct mapping,
incorrect inverse mapping, and invalid delivery. The factorial asks whether a
mapping that names the target and formulas that define its implementation are
complementary pieces of one discriminator.

### 4.3 Closed-menu field ablation

Eight authored statistical families are crossed with applicable and
inapplicable regimes, five arms (`none`, unqualified action, boundary,
check, full), two models, and two draws: 320 requests. The action menu is
closed. `boundary` adds a condition and alternative; `check` appends a public
check; `full` appends a switch rule. The arm comparisons are family-level
summaries. Because requests are separate stochastic generations, a contrast is
not a within-run transition and cannot identify a single-field causal effect.

### 4.4 Open-prior fit

A 352-cell study crosses 16 task identities, two formula states, three arms,
two models, and calibration/main phases. In the main 192 cells, material is
`none`, topical context, or a boundary description. The unresolved bottleneck
is intentionally not named by the boundary text. Public feedback is held for a
separate revision phase. This study tests whether boundary language alone is a
portable treatment.

### 4.5 Competing reports and acceptance

The target-identifiability audit has 288 calls: two models, inverse and mixed
candidate states, three delivery arms, 24 requests per cell. `source-only`
contains the sufficient current record. `report` adds a truthful report that
checks a competing convention. `report + acceptance` adds an explicit current
acceptance rule. We classify valid outputs as current, competing, or invalid;
we also preserve strict and prospective extraction because 43 responses reached
the length limit and 56 primary extractions changed after the saved response
was parsed. The post-hoc delivery decomposition does not repair responses or
turn separate calls into transitions.

### 4.6 Statistical summary

We report planned-denominator proportions throughout. To make finite-sample
uncertainty visible without implying a common population, the analysis script
computes 95% Wilson intervals for each arm and Newcombe intervals for selected
differences of proportions. These intervals are descriptive: they do not
correct for the authored task families, mutable service aliases, or the fact
that separate generations do not share a model seed. Family-level paired
win/loss/tie summaries remain the primary unit for the closed-menu contrast;
the interval figure is an arm-level sensitivity summary, not a significance
test.

The intervals constrain interpretation of the two most favorable diagnostic
contrasts. In the constructed information-deficit task, the both-minus-none
correct-mapping difference is +0.917 for DeepSeek (Newcombe 95% interval
[0.404, 0.985]) and +0.833 for GLM-Flash ([0.309, 0.953]). In the
inapplicable closed-menu regime, DeepSeek boundary-minus-action is +0.250
([−0.092, 0.495]), while boundary-minus-none is +0.125 ([−0.159, 0.360]).
The first contrast is compatible with a substantial local harm-prevention
effect, but both intervals are wide and include zero for the boundary
comparisons. These summaries describe the frozen requests; they do not correct
for authored task construction or establish population-level effects.

### 4.7 Continuous scientific endpoint replication

We froze a registration-ready replication protocol for one Matbench-derived bulk-modulus prediction
task to test whether a natural numerical endpoint would reproduce the earlier
development contrast. Four initial no-material generations were each copied
into N, background-only B, and background-plus-feature M revision branches
after identical public feedback, giving 16 planned calls. The primary paired
contrasts are B−N and M−N within draw; invalid programs retain their planned
denominator and contribute no imputed MAE. A fixed same-information reference
pipeline is reported separately. The four draws are repetitions of one task,
not independent scientific problems, and no pooled significance test is used.

## 5. Results

### 5.1 Source material changes search policy, but not enough to beat a fixed rule

The primary multi-target transfer study is the strongest evidence in this
paper because source material is frozen before target outcomes and the endpoint
is measured on twelve targets. DeepSeek's no-report arm starts with histogram
boosting 17/48 times, whereas both the source-winner and full-comparison arms
start with it 48/48 times. Full comparisons also reduce the retrospective
search gap and selection gap relative to no material. These are policy changes,
not evidence about internal anchoring: calls have independent service draws and
the final choice always agrees with the minimum available target-validation
score when it is delivered.

**Table 1. DeepSeek target endpoint and same-budget controls (normalized MAE; lower is better).**

| Policy | Mean target MAE | Search gap | Selection gap | Total regret |
|---|---:|---:|---:|---:|
| No report (N) | 0.306129 | 0.011854 | 0.003302 | 0.015156 |
| Source winner (W) | 0.304970 | 0.011508 | 0.002490 | 0.013998 |
| Full comparison (F) | 0.302568 | 0.010225 | 0.001370 | 0.011595 |
| Fixed forest/SVR rule | 0.300441 | 0.006369 | 0.003099 | 0.009468 |

The full comparison is modestly better than no report on this finite corpus
(F-N = -0.003561; 5 target wins, 5 ties, 2 losses), but it is worse than the
frozen fixed forest/SVR rule by 0.002127. The source-winner arm is not uniformly
better than no report (4 wins, 6 ties, 2 losses), and the full report harms the
bodyfat and galaxy targets relative to at least one control. This is the key
result: prior material changes search concentration, yet a simple same-budget
policy can cover better candidates and deliver a lower endpoint error. The
report therefore has finite policy-transfer value, not demonstrated general
agent utility. At the task level, a zero-call bootstrap over the twelve targets
puts F-N at [-0.000272, +0.008070] normalized MAE and fixed-rule minus F at
[-0.014878, +0.015288]. These are descriptive finite-corpus sensitivity
intervals, not population confidence intervals; they make clear that the mean
direction does not by itself establish a stable task-population effect.

GLM-Flash has incomplete delivery (44/48, 42/48, and 46/48 final choices for
N/W/F), so its quality contrasts are reported only on their contrast-specific
complete subsets and are not pooled with the DeepSeek estimate. Missing quality
is unavailable, not imputed.

### 5.2 Target information is useful when the task fact is genuinely missing

Table 2 gives the primary factorial. The combination of mapping and formulas
is decisive: both models reach 12/12 correct mappings. Either component alone
is weaker and asymmetric. DeepSeek obtains 6/12 from mapping only and 7/12
from formulas only; GLM-Flash obtains 10/12 and 4/12. The no-material arms
produce only 1/12 and 2/12. The result is a clean demonstration of target
specification under an information deficit. It is not evidence that the models
learned a general scientific concept or that a longer brief is universally
better.

**Table 2. Mapping × formula factorial (correct mapping / 12; invalid in parentheses).**

| Model | None | Mapping only | Formulas only | Both |
|---|---:|---:|---:|---:|
| DeepSeek | 1/12 (0) | 6/12 (1) | 7/12 (1) | 12/12 (0) |
| GLM-Flash | 2/12 (8) | 10/12 (2) | 4/12 (5) | 12/12 (0) |

The wrong-material arm is a useful negative control. In the 144-call cohort,
wrong material produces the inverse mapping in 10/12 for each model's main
sample, with no correct outputs. This demonstrates that the material can change
the decision; it does not identify internal anchoring. GLM-Flash also has
length-terminated and empty replies in the no-material and wrong arms, so
correctness and delivery must remain separate. The factorial's strongest claim
is therefore conditional: a complete task specification repairs a constructed
missing convention when the output contract is manageable.

### 5.3 Conditional boundaries prevent advice harm more than they add capacity

Table 3 reports the closed-menu ablation. DeepSeek's inapplicable regime is the
informative one. No material scores 14/16; unqualified action advice falls to
6/16; adding the applicability boundary restores 16/16. Thus the boundary beats
unqualified advice by 10/16, but beats no material by only 2/16. The large
contrast is primarily prevention of a harmful recommendation, not a ten-case
native capability gain. In the applicable regime, none, action, boundary, and
full all score 16/16; check scores 15/16. GLM-Flash scores 32/32 in every arm
and regime, a ceiling in this finite menu rather than evidence of a capability
limit.

**Table 3. Closed-menu field ablation (correct / planned).**

| Model | Regime | None | Action | Boundary | Check | Full |
|---|---|---:|---:|---:|---:|---:|
| DeepSeek | Applicable | 16/16 | 16/16 | 16/16 | 15/16 | 16/16 |
| DeepSeek | Inapplicable | 14/16 | 6/16 | 16/16 | 16/16 | 16/16 |
| GLM-Flash | Applicable | 16/16 | 16/16 | 16/16 | 16/16 | 16/16 |
| GLM-Flash | Inapplicable | 16/16 | 16/16 | 16/16 | 16/16 | 16/16 |

Boundary, check, and full are cumulative bundles. The check text is not
executed, so the data cannot establish that an agent would run a diagnostic,
recognize a contradiction, or retire a route. Boundary versus action also
bundles conditionality with an alternative route. The result supports a local
harm-prevention hypothesis and motivates a future factorial that executes and
scores the check.

### 5.4 “Decision boundary” without a named bottleneck is not enough

The open-prior study tests whether boundary wording generalizes across tasks.
Table 4 shows no such effect. DeepSeek scores 15/16 with no material and
16/16 with either topical or boundary material. GLM-Flash scores 16/16 in all
three arms. Boundary minus topical is zero in both formula states and both
models. The only nonzero contrast is DeepSeek boundary minus none in the
formula-absent state (+1/8 per half, or +1/16 in the pooled main total).

**Table 4. Open-prior fit (hidden-pass / 16 in each main arm).**

| Model | None | Topical | Boundary | Boundary − topical |
|---|---:|---:|---:|---:|
| DeepSeek | 15/16 | 16/16 | 16/16 | 0/16 |
| GLM-Flash | 16/16 | 16/16 | 16/16 | 0/16 |

The null is theoretically informative. A label such as “respect the decision
boundary” has no leverage when it does not identify the current unresolved
choice or give an executable distinction. The main study used 352 completed
cells, 147,199 prompt tokens, and 99,619 completion tokens; every planned cell
returned a response. Added text therefore has measurable context cost without
an observed endpoint advantage in this cohort. The result does not show that
checks or boundary-fit material are generally useless: the closed-menu study
provided a named inapplicable route, while this study deliberately withheld that
fit.

### 5.5 Truthful competing reports can redirect a sufficient candidate

Table 5 separates a source-only current baseline from a report about a
competing convention. For inverse candidates, DeepSeek falls from 22/24
current outputs with source-only to 18/24 after the report; acceptance recovers
20/24. GLM-Flash falls from 24/24 to 0/24 after the report and recovers to
18/24 with acceptance. The report is truthful about the convention it checks;
its problem is target misalignment. Acceptance helps locally but does not
surpass the sufficient source-only baseline.

**Table 5. Revision destinations (current outputs / 24; competing and invalid shown separately).**

| Model | Candidate state | Source only | Report | Report + acceptance |
|---|---|---:|---:|---:|
| DeepSeek | Inverse | 22 / 2 / 0 | 18 / 6 / 0 | 20 / 4 / 0 |
| GLM-Flash | Inverse | 24 / 0 / 0 | 0 / 21 / 3 | 18 / 3 / 3 |
| DeepSeek | Mixed | 23 / 0 / 1 | 24 / 0 / 0 | 23 / 1 / 0 |
| GLM-Flash | Mixed | 15 / 0 / 9 | 1 / 4 / 19 | 15 / 0 / 9 |

Cells are `current / competing / invalid`; the mixed state is included as a
stress test of extraction and delivery. GLM-Flash's inverse report-to-acceptance
change decomposes into 3 inverse-to-current and 11 invalid-to-current cases
relative to the generic report, whereas acceptance versus source has 4
invalid-to-current gains and 4 current-to-invalid losses. These are separate
calls, not an observed reasoning transition. The 43 length terminations and 56
extraction changes show why a raw current count can conceal delivery effects.
A report should therefore carry its target, its competing alternatives, and an
acceptance rule that is explicitly tied to the current objective.

![Figure 2. Selected contrasts with descriptive 95% Newcombe intervals. Each label shows the numerator and denominator for the two arms; intervals are finite-sample summaries, not pooled treatment effects.](figures/prior_effect_intervals.svg)

### 5.6 A continuous scientific endpoint exposes the delivery bottleneck

The registration-ready replication produced 9 executable predictors out of 16 calls.
The fixed same-information reference reached public MAE 0.097981 and final MAE
0.087197. Only one of four draws was jointly valid for either revision
contrast: B−N final-MAE delta was −0.000301 and M−N was 0.000000. Total
delivery deltas over all four draws were zero because failures occurred in
different branches. The best M output (final MAE 0.086670) had an invalid N
counterpart and is therefore not a paired gain.

**Table 6. Continuous scientific endpoint replication (lower MAE is better).**

| Contrast | Cohort predictors valid / planned | Paired-valid draws / 4 | Paired final-MAE delta | Total delivery delta |
|---|---:|---:|---:|---:|
| B−N | 9/16 overall cohort | 1/4 | −0.000301 | 0 |
| M−N | 9/16 overall cohort | 1/4 | 0.000000 | 0 |

This cohort does not reproduce the earlier single development draw with a
0.013672 M−N improvement. It therefore identifies a replication boundary:
quality cannot be evaluated for an undelivered predictor. However, operational
value can be evaluated if a failure cost is declared.

A zero-call selection audit retains all four revision draws. Each comparison
has one both-valid draw, one prior-only valid draw, one N-only valid draw, and
one neither-valid draw, despite identical 2/4 marginal delivery rates. With a
shared failure cost c, the planned-request loss difference is −0.000478 for
B−N and −0.000072 for M−N, independent of c here because the numbers of failed
requests are equal. The latter comes entirely from discordant-valid draws,
whereas the common-valid M−N difference is zero. These are descriptive
MAE-equivalent policy losses under an explicit cost convention, not imputed
scientific scores for failures or new model results. One B draw remains
transport-unknown and is counted as no recorded evaluable output. The audit
shows why equal delivery rates and pre-specified validity rules do not establish
comparable survivors; it does not establish a stable causal or cross-task gain
(Supplement S1.3).

A separate seven-case, four-family PDE screen completed 56 requests, with the
same initial program and execution feedback shared across N/B/M revisions.
Method material produced 11/14 valid revisions versus N's 10/14; M-N
case-equal planned loss was -0.071445, while the nine common-valid pairs
contributed only -0.000017459 to that difference. A Stokes recovery explains
much of the contrast: adding only a MUMPS factor-backend option to saved N code
reproduces M's field exactly; removing it from M restores solver failure,
masked by a zero-output fallback. These are post-hoc program interventions,
not prospective agent baselines. The shortcut-resistant high-contrast case
shows no M-N gain. The frozen protocol's primary-endpoint hierarchy is
ambiguous; both endpoints and all failures are retained. This extends the
implementation-recovery boundary without establishing general method utility
(Supplement S5.10).

A frozen three-micro-task repair probe adds a preservation boundary. Of 36
planned cells, 25 returned responses and 11 remained provider-censored. Strict
validated deliveries were N 7/12, RAW 9/12, and COMPILED 4/12. Post-hoc
single-code-block extraction rescued five format failures without editing code;
all 25 returned programs then passed local numerical acceptance, including all
five observed no-prior matched repairs. In three both-response mismatch pairs,
RAW and COMPILED both retained task validity in 3/3 cases and produced no
harmful edits, while AST preservation was 1/3 versus 3/3. Thus explicit
preserve instructions changed editing behavior without an observed recovery
or harm-prevention gain. Unequal service losses, supplied gate decisions,
small authored tasks, and post-hoc extraction prevent a general compiler
efficacy claim (Supplement S5.11).

## 6. Prior Utility Audit: predictions and evidence

PUA is a decision rule for evaluating a proposed prior, not a new prompting
format. Before model calls, the evaluator records the missing fact, the legal
alternatives, the observable discriminator, the public check, the update after
failure, and the same-information control. The protocol then asks three
ordered questions:

| Gate | Pre-specified prediction | Required evidence | Failure label |
|---|---|---|---|
| G1: gap | Removing the material lowers target agreement or leaves a registered fact unresolved. | Counterbalanced no-material or omitted-fact control. | Redundant prior |
| G2: leverage | The material changes a consequential legal action while alternatives remain available. | Frozen action registry and first-decision trace. | Descriptive context |
| G3: utility | The declared endpoint improves after delivery and interface controls, with policy loss and artifact quality distinguished. | Complete planned denominator, declared failure cost, common-valid quality, and deterministic same-information rule. | Delivery-mediated value, scientific-quality unresolved, or endpoint-null |

The contract is falsifiable in both directions. A prior can pass G1 and fail G2
if the agent ignores it; pass G2 and fail G3 if the route is misfit or the
artifact is invalid; or pass all three without implying cross-task
generalization. The protocol therefore reports the first failed gate as the
primary mechanism interpretation. G3 reports operational value and scientific
quality separately: a delivery-mediated improvement can be useful even when
method-selection quality is unresolved. G1 and G2 outcomes do not filter the
planned-request endpoint sample.

### Evidence mapped to the audit contract

The results support a three-gate criterion for calling a prior endpoint-useful.
First, the task must contain an identifiable prior gap: the relevant fact is
not already specified or reliably recovered by the no-material agent. Second,
the material must change an auditable consequential decision, rather than only
the explanation. Third, the endpoint must be evaluated on the planned requests
under a declared failure rule, with common-valid quality reported separately
and interface, parser, and output-budget differences controlled. A study that
fails a gate still gives a useful diagnosis, but
it licenses a narrower label: target-information repair, policy redirection,
harm prevention, realization, or delivery support. The three gates summarize
the evidence in this paper; they are not a necessary-and-sufficient causal law.

The four conditions make the boundary more precise than document quality or
truthfulness alone. A report can be true yet fail target fit when it describes
another convention or population. It can fit the target yet fail decision
leverage when the no-material policy already selects the same route. It can
change a route yet fail executable discrimination when no observation tells the
agent when to abandon it. Finally, even a checked route can fail artifact
quality when the output is invalid, the interface changes the treatment, or the
endpoint is unchanged. The condition-transfer contrasts track delivery rather
than an observed increase in correctness among valid programs. This can be
operational value, but conditioning on those programs does not isolate a causal
scientific-method effect. The continuous-endpoint audit similarly separates
policy loss from its common-valid quality contrast.

The source-to-target study passes the decision-change gate: the histogram-first
proposal rate rises from 17/48 without a report to 48/48 with a full report.
It does not pass the stronger utility comparison against the frozen
same-budget rule, whose mean normalized MAE is lower. The factorial passes the
target-information gate for a constructed omitted convention, but does not
test transfer of scientific method knowledge. The closed-menu boundary result
is more consistent with preventing harm from an inapplicable recommendation
than with adding broad native capability; its boundary-minus-none interval is
wide and includes zero. The open-prior study shows that a boundary label alone
does not add visible utility when the bottleneck is unnamed. Finally, the
continuous-endpoint replication does not pass a stable utility gate: only one
of four draws is common-valid and its paired M−N difference is zero.

Thus, the strongest cross-cohort conclusion is diagnostic: prior value depends
on fit to a live decision, while a changed action, a valid artifact, or a
single favorable score is insufficient evidence of endpoint utility. The
evidence also identifies four recurring failure modes.

**Redundancy.** When the no-material arm is already at 15/16 or 16/16, added
context has little positive slack. The open-prior and GLM ablation ceilings are
examples. A high-quality source report cannot create endpoint headroom that
does not exist.

**Misfit.** A truthful recommendation can be wrong for the current target. The
competing-report study is a direct counterexample. A source's validation success
is evidence about its own convention and population; it is not automatically an
acceptance rule for the present task.

**Irreversibility.** Unqualified action advice can suppress a native route when
the condition does not hold. Conditional boundaries restore the alternative in
the ablation, but the study does not show that textual checks are executed.
Future designs should log the first route, the public check, the pivot, and the
final endpoint in the same trajectory.

**Baseline substitution.** A report can improve an agent's first action while a
fixed rule with the same information and budget performs better overall. The
PMLB transfer makes this failure observable: F changes policy and reduces
retrospective search gap, but the forest/SVR control reaches lower final error.
Any claimed prior benefit must therefore survive a deterministic policy control,
not only a no-material comparison.

These conditions imply a practical brief schema:

| Field | Required question | Audit artifact |
|---|---|---|
| Target | What exact convention or objective is scored? | Counterbalanced target check |
| Alternatives | Which legal route remains if the recommendation does not fit? | Closed-menu or open-menu action log |
| Discriminator | What observable property separates routes? | Input/type/shape/metric record |
| Check | What public result can reject the route? | Executed check and raw output |
| Update | What changes after failure? | Pivot trace and final candidate |
| Cost | What context and output budget does the brief consume? | Prompt/completion token audit |

This schema is an audit instrument, not a validated selector. It also clarifies
why source-only and simple-rule controls matter. In earlier utility-transfer
artifacts, all 16 evidence choices matched a deterministic source-validation
rule, while target-population ordering changed for a neighbor feature block.
Those historical results are retained in the supplement and are not pooled with
the transfer study, four diagnostic cohorts, or continuous-endpoint replication.
They show that a report can be useful as a measurement
record without proving that an agent needs the report to make the choice.

An external PMLBmini stress test sharpens the representation boundary. Across
three datasets, three outer folds, and three agent seeds, a verified-policy brief
was above no brief in the saved outer-test ROC-AUC summaries, but its contrast
with an evidence-matched free-text brief was negligible in one campaign and
only modest in the second. The two campaigns reuse block keys and splits, and
one has a registered-model mismatch, so they remain separate descriptive runs.
This supports a content and decision-fit interpretation of prior value rather
than a general structured-format advantage.

## 7. Implications for EGAB

EGAB should compile evidence around decisions, not around document sections.
For each proposed method, the brief should state the current target, the route
it is meant to influence, the condition under which it applies, and the public
check that can retire it. A long background section can remain available as
reference, but it should not be counted as an intervention unless it changes a
registered action or endpoint.

Evaluation should record stages without filtering the primary cohort. Test
target agreement with paired or counterbalanced conventions, then inspect
implementation realization and artifact validity. Report the declared
planned-request policy endpoint alongside conditional artifact quality.
When feedback is available, report first-shot correctness and later recovery
separately. For competing reports, classify current, competing, and invalid
outputs; do not infer a within-run transition from two calls. For search tasks,
compare the agent with a deterministic same-information policy under the same
budget. These controls make a positive result interpretable and a negative
result useful.

The experiments also suggest a sharper research program. Construct independent
tasks where the unresolved bottleneck is pre-registered as target, route,
applicability, or utility. Randomize matched material that differs in one
boundary field, execute the public check, and record whether the agent pivots.
Then vary headroom and feedback reliability. The primary estimand should be the
planned-request policy contrast in a task stratum defined before intervention;
conditioning on whether an agent realizes the bottleneck is a different,
descriptive analysis.

The next decisive experiment should hold the source experience fixed while
crossing two factors: concrete versus abstract action description, and omission
versus retention of an observable applicability condition. Targets must be
independently generated, share a complete objective and evaluator, and expose a
public condition check without revealing the answer. The primary contrast is
the interaction in endpoint utility between abstraction and condition retention,
with initial-candidate state and delivery retained in the denominator. This
design directly tests whether a transferable prior must preserve *when not to
apply* its source method. Until that experiment is run on independent task
families, PUA should be treated as a falsifiable audit contract rather than a
validated universal selector.

## 8. Limitations

The PMLB cohort is a finite, custom numeric-encoding corpus rather than a
representative population of scientific tasks. Two insurance targets are
related, several source/target pairs may share domain structure, and calls use
service aliases without immutable backend versions. The deterministic rule was
frozen prospectively within this analysis, but its result is still a corpus
summary rather than a population guarantee. The remaining cohorts are authored
and selected diagnostics, not representative task samples. The factorial
creates an omitted convention; its 12-task arms are small and the wrong-material construction differs in length and formulas. The
closed-menu study reuses eight families, has two draws without a shared API
model seed, and bundles boundary text with an alternative route. The check and
full arms are cumulative, and no check is executed. The open-prior null is
therefore a test of a deliberately weak boundary description, not a verdict on
all conditional briefs.

The revision audit uses separate generations, changing candidate states and
sometimes output length. GLM-Flash length termination and extraction changes
are part of the endpoint, not silently repaired. Public reports and acceptance
rules are authored interventions; the results do not measure internal trust,
attention, anchoring, or harmful obedience. Model aliases, service scheduling,
and unavailable immutable backend seeds limit stochastic replication.

The continuous scientific replication is one Matbench-derived property task
with four stochastic draws. Only 9/16 programs were executable and only one
draw supplied a common-valid M−N or B−N pair. Its null paired contrast does not
estimate general scientific utility, and the fixed reference is an
information-control artifact rather than an agent baseline. The earlier
development cohort has one complete M−N comparison; the two cohorts are
reported separately and cannot establish a replicated method-selection effect.

A separate 480-cell source-to-target condition-transfer cohort provides a
related boundary check. Adding an applicability condition, public check, and
fallback to an abstract prior increased applicable-arm correctness by 1--2
cells per model and candidate state, but each increase was entirely due to
delivery validity; correctness among already valid programs did not increase.
The concrete-code contrast was inconsistent, and GLM-Flash had substantial
length censoring. We therefore treat this cohort as supplementary evidence
against an unqualified “more conditional prior is better” claim, rather than
as a new estimate of EGAB utility (full details in Supplement S4.4).

Pre-specifying artifact validity does not eliminate treatment-induced selection.
The continuous cohort's equal revision delivery rates conceal different valid
draws. Its all-request loss calculation depends on a stated shared failure
cost and the saved scientific endpoints, while common-valid quality is a
selected descriptive contrast. Neither identifies an always-valid causal
effect without a stable counterfactual generation unit and additional design
assumptions. Raw MAE supplies no finite assumption-free completion bound.

The broader development sequence contains scientific repair, search, EEG, and
sensor studies with their own split, delivery, and dataset limitations. They
remain available in the supplement as stress tests and negative evidence; they
are not combined with the four core cohorts to estimate a common effect. No
study implements a general autonomous EGAB loop, and no result establishes a
universal structured-format advantage or net cost saving.

The supplementary multi-library code-agent stress test adds a separate
measurement limitation: removing an outer XML wrapper from saved responses
rescued some failures and reversed selected matched-versus-base signs, while
length-censored responses could not be replayed. It therefore supports the
parser-replay and interface-equivalence controls in the audit protocol, not a
claim that matched knowledge is harmful or beneficial across coding tasks.

## 9. Conclusion

The contribution of this paper is Prior Utility Audit: a falsifiable contract
that separates an information gap, decision leverage, and endpoint accounting.
Planned-request policy value and common-valid quality answer different questions;
a frozen validity rule does not make the survivor set independent of treatment.
Prior material should therefore be judged by decision-policy transfer,
not by whether it changes a first action or makes a document look more structured.
In the strongest
multi-target result here, a full source comparison changed search concentration
and modestly reduced target error, yet a fixed same-budget rule performed better.
The diagnostic cohorts explain why: complete specifications can repair a real
target gap, conditional advice can prevent a harmful route, a boundary label
without a named bottleneck is inert, and a truthful competing report can be
misaligned with the current objective. The condition-transfer and continuous
endpoint cohorts show that delivery and realization must be separated from
scientific utility.

The resulting EGAB contract is therefore testable and narrow: identify the live
decision, distinguish legal alternatives, attach an executable check, state a
reversible update, and compare against a same-information deterministic policy.
The present evidence supports this audit framework and its failure boundaries;
it does not validate a universal briefing format or a general autonomous-agent
gain. PUA is therefore ready for prospective registration, while universal
agent-level efficacy remains an open empirical question. A true EGAB method
claim still requires a matched adaptive multi-task study with sealed traces and
independent endpoint scoring.

## References

1. Lewis et al. (2020). *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*. https://arxiv.org/abs/2005.11401
2. Yao et al. (2023). *ReAct: Synergizing Reasoning and Acting in Language Models*. https://arxiv.org/abs/2210.03629
3. Shinn et al. (2023). *Reflexion: Language Agents with Verbal Reinforcement Learning*. https://arxiv.org/abs/2303.11366
4. Zhao et al. (2023). *ExpeL: LLM Agents Are Experiential Learners*. https://arxiv.org/abs/2308.10144
5. Wang et al. (2024). *Agent Workflow Memory*. https://arxiv.org/abs/2409.07429
6. Guo et al. (2024). *DS-Agent: Automated Data Science by Empowering Large Language Models with Case-Based Reasoning*. https://arxiv.org/html/2402.17453v5
7. Madaan et al. (2023). *Self-Refine: Iterative Refinement with Self-Feedback*. https://arxiv.org/abs/2303.17651
8. Gou et al. (2023). *CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing*. https://arxiv.org/abs/2305.11738
9. Huang et al. (2023). *Large Language Models Cannot Self-Correct Reasoning Yet*. https://arxiv.org/abs/2310.01798
10. Gao et al. (2023). *RARR: Researching and Revising What Language Models Say, Using Language Models*. https://arxiv.org/abs/2210.08726
11. Packer et al. (2023). *MemGPT: Towards LLMs as Operating Systems*. https://arxiv.org/abs/2310.08560
12. Liu et al. (2023). *Lost in the Middle: How Language Models Use Long Contexts*. https://arxiv.org/abs/2307.03172
13. Kim et al. (2026). *Memory Transfer Learning: How Memories are Transferred Across Domains in Coding Agents*. https://arxiv.org/html/2604.14004
14. Gloaguen et al. (2026). *Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?* https://arxiv.org/html/2602.11988v3
15. Dunn et al. (2020). *Benchmarking Materials Property Prediction Methods: The Matbench Test Set and Automatminer Reference Algorithm*. https://doi.org/10.1038/s41524-020-00406-3
16. Frangakis and Rubin (2002). *Principal Stratification in Causal Inference*. https://pmc.ncbi.nlm.nih.gov/articles/PMC4137767/
