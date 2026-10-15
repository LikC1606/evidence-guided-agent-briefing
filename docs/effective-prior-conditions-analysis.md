# What Kind of Prior Helps an Agent?

## Result of the re-analysis

The current evidence does not support a claim that EGAB's structured rendering is
the active ingredient. It supports a narrower and more useful claim:

> The promising unit is a task-local decision discriminator: material that
> resolves a consequential choice or constraint the current Agent fails to
> apply, at lower cost than native discovery or repair.

This is a working conditional account of prior value. It predicts benefit and harm.
It also gives EGAB a clearer role: EGAB is a compiler and audit surface for
decision-relevant evidence, while the scientific contribution is the testable
account of when that evidence should matter.

The historical re-analysis is descriptive. It reads the frozen DS-1000,
ScienceAgentBench, PMLB-mini, mismatched-prior, rerun, and Stage-4 artifacts
without rerunning those tasks. The row-level historical evidence matrix is
`paper/analysis/results/effective_prior_evidence_matrix.csv`. Two subsequent
closed-menu diagnostics are reported separately below; none of the studies is
pooled as if it were one experiment.

## 1. The prior-value chain

Prior value should be analyzed through a decision-and-update chain:

```text
prior gap -> decision leverage -> executable check -> reversible update
```

**Prior gap** is information that is needed for the task but is not reliably
recovered from the task text, the model's default behavior, or the public API.
Examples include a non-obvious domain method, a representation choice, or a
known invalid route. Information already in the prompt can still help as a
reminder or an operational translation; it is not evidence of new knowledge.

**Decision leverage** means that the information changes the next legal action,
not merely the Agent's explanation. The strongest unit is a small conditional
rule: when a visible scaffold has property `x`, try route `a`, because it
preserves contract `y`; otherwise retain the native alternative. A long list of
facts can have high truth value and zero decision leverage.

**Executable check** connects the recommendation to a public observation: a
shape, type, metric, test, diagnostic, or other result available before the
hidden endpoint. Without a check, the Agent has less basis to distinguish a useful route
from a plausible story. A sentence saying "check the shape" does not establish
that a check ran, or that it distinguishes the important alternatives.

**Reversible update** states what to do after the check fails. A prior must rank
or propose actions without silently deleting legal alternatives. This is the
condition for controlling lock-in risk under uncertain advice.

Checks and reversible updates are robustness requirements, not proved necessary
conditions for any positive effect. A correct method hint can improve one-shot
success without feedback. The current artifacts do not establish that every
link is required, nor that all links together are sufficient.

The chain explains why format alone is weak. A table, card, or policy file can
make a claim easier to inspect, but it cannot create a prior gap, decision
leverage, or feedback signal that the underlying material lacks.

## 2. Two prior classes, two mechanisms

The results separate two kinds of prior that were previously conflated.

| Class | What it adds | Primary mechanism | Best regime | Main failure |
|---|---|---|---|---|
| **Content prior** | A method, representation, API idiom, constraint, or failure boundary | Adds knowledge, redirects attention, or translates a requirement into an operation | A consequential choice or neglected constraint remains unresolved | Irrelevant content or the wrong boundary can redirect a correct route |
| **Policy prior** | Search order, candidate granularity, avoid-list, pivot trigger, or verification rule | Reduces search variance and repeated or overfit actions | Evaluation is noisy or expensive and the search space is broad | Over-constrains a low-dimensional or nearly solved task |

Feedback is a third channel, not a prior class. It arrives after an action and
mainly affects recovery. Treating feedback as prior knowledge obscures the
substitution between early route selection and later error correction.

### 2.1 The unresolved bottleneck matters more than the library label

The same truthful material can be useful, redundant, or harmful depending on
where the current Agent's trajectory breaks. The audit distinguishes four
bottlenecks; they are diagnoses of observed candidates, not latent-knowledge
measurements.

| Bottleneck | Observed example | Candidate useful material | What cannot be inferred |
|---|---|---|---|
| Method not selected | Clintox native uses generic sklearn while injected arms choose DeepChem/ECFP | A condition linking the molecular task to the domain route | Route adoption alone does not establish endpoint benefit |
| Visible requirement not applied | 328 omits the supplied short-length example; 944 selects nonzero rather than zero mask entries | A minimal branch or predicate reminder tied to the visible example | Failure does not prove the model lacked the fact |
| Method implemented with a semantic or return-contract error | 772 already uses quad; 993 already uses softmax but returns `conf.item()` | Signed-CDF boundary or tensor-return check | More API facts need not fix the error |
| Interface or extraction failure | 950/977 stored bodies lack first-line indentation; 421 has an unspecified signature | A corrected common interface and public calling contract | Treatment-specific packaging repairs do not establish knowledge value |

This distinguishes **knowledge addition**, **attention redirection**, and
**operational translation** from an **interface repair**. The first three are
possible material mechanisms; the fourth should be repaired symmetrically
before a knowledge experiment. In particular, a library-matched brief is not
necessarily bottleneck-matched. For task 772, "use specialised routines" does
not distinguish signed from absolute deviation; for 993, "use softmax" is
already in the prompt and the base code.

The mechanism audit is in `docs/ds1000-prior-mechanism-audit.md` and
`paper/analysis/results/ds1000_base_failure_mechanisms.csv`. A new static audit
covers 16 task-arm cells for 950/977: all six base attempts fail parsing as
stored and parse after adding first-line indentation. A synthetic valid body
loses parseability under the legacy `.strip()` extractor; a neutral first
comment prevents this. Raw replies were not retained, so this proves an
extractor vulnerability and an alternative explanation, not the cause or
corrected endpoint of each historical response.

## 3. Formal estimand

Let `a` be the first legal action, `p0(a|s)` the native Agent distribution,
and `pP(a|s)` the distribution after prior `P`. Let `u(a,s)` be the expected
downstream utility under the task budget. The early value of the prior is:

```text
V_early(P) = E_s [ sum_a (pP(a|s) - p0(a|s)) u(a,s) ]
```

This is useful only when the prior changes action probabilities. A change in
wording, self-report, or final explanation is not evidence for `V_early`.

For a finite budget, the measured value also includes recovery and cost:

```text
V_budget(P) = V_early(P) + V_recovery(P, F) - C_context(P) - C_lockin(P)
```

`F` is the quality of public feedback. `C_lockin` includes repeated failed
actions, delayed pivoting, and lost exploration. Task headroom acts as a gate:
when the native Agent is already at a ceiling, `u(a,s)` has little positive
slack; at a capability floor, the proposed actions may all be below the
competence threshold. Therefore a pooled average is not the primary estimand.

The practical observable decomposition is:

1. **First-shot correctness gain:** treatment success on tasks missed by the
   native arm. Route gain requires separate route annotation.
2. **Later success:** distinguish new independent samples without feedback from
   corrections made after a public failure.
3. **Harm:** treatment failures on tasks solved by the native arm, or extra
   calls and repeated actions after contradiction.
4. **Efficiency:** success per model call or incumbent area under the budget
   curve.

### 3.1 Rescue, harm, and why headroom is not enough

For a coupled binary-outcome comparison, let `p0` be native success probability,
`g = Pr(Y_P=1 | Y_0=0)` the rescue rate, `h = Pr(Y_P=0 | Y_0=1)` the harm rate,
and `c` incremental cost in the same utility units. Then:

```text
Delta U = (1 - p0) * g - p0 * h - c
```

This is an outcome decomposition, not a fitted model or a causal identification
result. The cross-arm joint distribution requires an explicit coupling, and
one stochastic generation per task cannot identify these latent rates. It does
show the trade-off: at `p0=0.9`, even `g=0.5` yields only 0.05 gross gain, so
harm must be below about 0.0556 before any additional cost. At `p0=0.5`, the
same rescue rate allows more harm. These are hypothetical arithmetic examples.

Headroom bounds the possible benefit but does not predict it. A hard task with
the wrong kind of prior can remain unsolved. A prompt-explicit fact can still
increase `g` by redirecting attention. A novelty-only score, a method-name count,
or a library-match label therefore cannot substitute for bottleneck fit.

## 4. What the frozen evidence says

### DS-1000: content acts where headroom is located

The base arm solved 60/68 tasks at budget, leaving only eight tasks available
for improvement. Seven of those eight failures were in Numpy or Pytorch; the
three API-shaped libraries Pandas, sklearn, and Matplotlib had no base failures
at budget. Adding brief content improved the endpoint by four or five tasks
without regressing any of the 60 base successes in the prose and structured
no-feedback arms. This is a concentrated headroom result, not a uniform
library effect.

The stronger process split is more informative than the pooled endpoint:

- `egab` was 61/68 on the first shot versus 58/68 for `base`.
- `feedback` was 57/68 on the first shot but 65/68 at budget.
- `egab` and its evidence-equivalent prose control both ended at 66/68.
- `egab_v2` ended at 67/68, while its prose control ended at 68/68.

However, no-feedback prose has the same first-shot count as base (58/68), and
structured no-feedback material adds only one (59/68). Their larger budget gains
include independent resampling, not observed feedback repair or measured route
selection. The structured wrapper adds no final-score advantage in the matched
controls. Content, procedural cues, stochastic samples, and feedback remain
possible contributors; the interface audit further limits a knowledge-only
interpretation.

### ScienceAgentBench: the cleanest prior-gap case

In the Clintox instance, the task did not specify the decisive domain route.
The native Agent used generic sklearn/RandomForest, while every injected arm
used the expert-specified DeepChem + ECFP + MultitaskClassifier route. In the
EOF and Joint NMF instances, the method was already named or recoverable from
the prompt, and injection did not separate the arms. This is the most concrete
definition of prior gap in the current project: a missing method choice, not
additional prose about a known method.

The sample is three instances and the endpoint is a mechanism pilot, so this is
not a general efficacy estimate. It is evidence for a task-selection rule.

### PMLB-mini: policy priors trade variance for exploration

The verified policy used linear-first search, one atomic field change, explicit
avoid-list constraints, and a pivot trigger. It was sometimes better than prose
on medium/high-dimensional data, including `molecular_biology_promoters`
(+0.0103 ROC-AUC) and the v10 aggregate (+0.0068). On the low-dimensional v13
set, it was worse than prose (-0.0042 overall), while `NO_BRIEF` was best.

An interpretation compatible with the results is that conservative policies
reduce search noise in some broad search spaces while suppressing exploration
elsewhere. Neither dimensionality nor a near-ceiling result establishes that
mechanism. The observed boundary is the negative policy contrast, not measured
lock-in. Search noise, route suppression, and pivot behavior require direct tests.

### Mismatched priors: relevance is part of quality

In the DeepSeek 16-task pilot, matched versus deliberately wrong-library prior
material differed by +7/16 tasks at the first shot and +4/16 at budget. The
mismatched prior was also below the no-prior baseline by five first-shot and
four budget tasks. The direction was not reproduced cleanly for GLM-Flash,
which had incomplete and near-ceiling records, so the result is a harm signal,
not a universal effect size.

This motivates a stronger requirement than truth in isolation: applicability to
the task's unresolved boundary. It does not establish relevance causality:
Stage 2 also changed framing, and matched-vs-base first-shot gain reversed from
+2 to -2 tasks on the rerun. In the larger Stage-4 cohort, matched content was
below base in both models before parser normalization; matched-vs-mismatched
effects were small, and DeepSeek's normalized first-shot contrast reversed
direction. The theory must explain these counterexamples rather than retain
only the favorable 16-task pilot.

### Boundary screens: headroom is not optional

BixBench reached 1/8 for every arm, consistent with a capability floor. The
SciBench base screen reached 9/9 before treatment arms were run, consistent
with a ceiling. These are screens, not pooled null effects, but they show why a
prior study should pre-specify headroom strata rather than interpret every null
as prior failure.

## 5. The stronger contribution for EGAB

The contribution should be stated as an **effective-prior test**, not a claim
that EGAB formatting improves agents:

1. EGAB defines a pre-run interface for converting human or literature insight
   into task-local, auditable decision units.
2. The paper introduces the prior-value chain and separates content priors from
   policy priors and post-action feedback.
3. It distinguishes new knowledge from reminders and operational translations,
   and predicts a material-by-bottleneck interaction.
4. It predicts limited benefit or harm from redundant advice, inappropriate
   transfer, interface defects, and policies that suppress useful exploration.
5. It turns EGAB's negative structure controls into evidence for the theory:
   equivalent prose can carry the same decision value, so structure is an
   implementation variable rather than the scientific mechanism.

The falsifiable unit is not “does EGAB win?” It is:

```text
does a prior change a missing high-value decision,
and does the task provide enough feedback and headroom for that change to pay?
```

### 5.1 What EGAB should compile

For each proposed unit, EGAB should ask which unresolved choice it changes,
which tempting alternative it distinguishes, and what visible condition decides
between them. A library name or an authoritative source is insufficient.

| Observed bottleneck | Weak material | Decision discriminator to test |
|---|---|---|
| Signed-CDF semantics (772) | Use specialised Scipy routines | For a one-sided CDF retain the signed deviation; below the mean the CDF is below 0.5, and at the mean it is 0.5 |
| Zero-valued mask selection (944) | Use tensor indexing | Translate the task's requested predicate first: selecting zero entries and selecting nonzero entries are different routes |
| Tensor versus scalar output (993) | Apply softmax | Preserve the required return representation; `.item()` discards tensor shape and type, even if the number is correct |
| Search variance (policy tasks) | Always prefer a linear model | Use a simple baseline when its public validation signal is competitive; allow a pivot when a competing route shows a reproducible improvement |

These are explanatory examples authored after viewing historical failures, not
new treatment results or a claim that the snippets improve the task endpoint.
They illustrate what an auditable unit should name. The parser vulnerability
instead belongs in the common harness: fixing it only for the prior arm would
confound knowledge and execution. A public contract omitted from a benchmark
must also be disclosed to all arms, not supplied through privileged prior content.

The scientific contribution is still incomplete. A taxonomy and a plausible
chain do not establish novelty or efficacy. The concrete empirical claim worth
testing is an interaction: true material addressing the preregistered bottleneck
should outperform equally true material about another boundary in the same
library, after interface control. Separately measuring prompt-absent and
prompt-present facts determines whether the gain comes from knowledge addition
or better use of existing information. This is what would make the analysis
useful for EGAB selection, rather than merely justify a richer card format.

## 6. Design for the next experiment

The next experiment should directly test **material-by-bottleneck fit**, not add
another broad matched-library arm. Use a fresh, publicly specified cohort with
method-choice, semantic/contract, and search-control tasks. Define the boundary
and legal public check before treatment outcomes. Estimate native success on
separate calibration draws; do not label a task high-gap because its one base
sample failed, or select tasks by treatment wins.

First fix common extraction and interface behavior. Every arm should receive
the same neutral output header and have raw replies retained. Freeze identical
budget, delimiter placement, parser, and a shared public check protocol.

Within each task, compare four arms:

| Arm | Material | Question answered |
|---|---|---|
| A | No domain material | Native reference |
| B | True guidance from the same library about a different boundary | Is broad topical relevance sufficient? |
| C | A true statement targeting the preregistered unresolved boundary | Does bottleneck fit outperform topical relevance? |
| D | The same decision content as C plus an executed discriminating public check | Does checking add value beyond stating a check? |

For eligible tasks, independently vary whether the key fact is already stated
in the task prompt. A C benefit only when absent supports knowledge addition;
a benefit also when present supports attention or translation. Match rendering,
length as closely as possible, and outcome logging across B/C. Supply no hidden
answers, scored signature details, or check expected values drawn from evaluators.
For policy tasks, use public search uncertainty and verification cost rather
than dimensionality alone as the hypothesized moderators.

Primary endpoints are C-minus-B first-action boundary compliance and its
interaction with the preregistered bottleneck class; a short semantic predicate
or interface check is preferable to inferred prior-use language. Secondary
outcomes are first-shot correctness, original and normalized interface success,
budgeted endpoint, harm on calibrated easy tasks, and total calls/tokens. Log
route identity, actual checks, and contradiction-to-pivot behavior when the task
supports them. A mixed-effects interaction model is a later analysis choice,
not a substitute for sufficient independent task blocks.

Falsifiers are explicit: if C does not outperform B after interface control,
bottleneck fit has not been established; if C acts only through formatting,
the semantic claim fails; if D shows no advantage, checking is not supported in
that regime. The historical eight failures explain these predictions but must
not be reused as confirmatory evidence for priors authored from their outcomes.

This is a proposed open-task experiment. The closed-menu field ablation
reported below is a separate completed diagnostic, not evidence from that
proposed open-task design.

## 7. Claim boundary

The current results support a conditional design theory and several consistent
descriptive patterns. They do not establish a universal scalar prior-quality
score, a causal effect of any single card field, a general defeasibility or
anchoring mechanism, or a stable endpoint advantage for EGAB across models.
The next contribution must therefore measure route changes and contradiction
updates directly; final score alone cannot identify the mechanism.

## 8. New closed-menu field ablation

The subsequent five-arm diagnostic separates an unqualified recommendation
from an applicability condition plus alternative, then appends check text and
a switch rule. Among DeepSeek's 16 inapplicable-regime decisions, the arms
scored 14/16 with no material, 6/16 with unqualified advice, and 16/16 with the
conditional bundle. The 10/16 conditional-versus-action difference includes
eight decisions where the no-material arm was already right; the net
conditional-versus-no-material difference is only 2/16. The result therefore
points more clearly to preventing bad advice transfer than to adding general
capability. GLM-Flash scored 32/32 in every arm, so it is at ceiling for this
suite.

Appending a textual check leaves the inapplicable DeepSeek score at 16/16 and
coincides with one applicable-regime error; appending a switch rule restores
32/32 in this single run. Since the check was not executed and cells were
separate generations, neither incremental check value nor error recovery is
identified. The full diagnostic and execution audit are in
`paper/analysis/results/prior_field_ablation_analysis.md`.

The run also received 320 HTTP 401 responses at the client's default service
domain. A read-only endpoint check identified the prior verified WestlakeHPC
endpoint; the full identical frozen manifest was rerun there, yielding 320/320
valid responses. The failed attempt is preserved separately and excluded from
model-performance scoring. Across both field diagnostics, the boundary effect
direction recurs, but the family set and prompts are not independent; treat
this as local mechanism evidence rather than confirmatory replication.

## 9. Open-code follow-up: fit advantage remains unestablished

The next round executed 352 frozen calls: 64 independent no-material
calibration requests, 96 main candidates, and 192 revision branches from the
same main candidates. Four new statistical families each had two estimands
and formula-absent/present task variants. All calls returned normal responses;
none was transport-unknown or length-terminated.

| Model | Main no material | Main true topical | Main decision-boundary |
|---|---:|---:|---:|
| DeepSeek | 15/16 | 16/16 | 16/16 |
| GLM-Flash | 16/16 | 16/16 | 16/16 |

Boundary-over-topical was zero in every model-by-formula block. DeepSeek's
single main no-material failure imported NumPy under a standard-library
constraint; it was not a missing-estimator failure. Calibration had two
formula-absent scientific errors (14/16 versus 16/16 with the formula), but
both disappeared in main no-material draws. This exposes why one observed
baseline failure does not identify a reproducible information bottleneck.

From 48 DeepSeek main candidates, public revision passed 48/48 and masked
revision 47/48. The sole public-only recovery fixed the NumPy dependency;
GLM-Flash was 48/48 for both feedback branches. Public feedback bundles
executed observations with public expected outputs first revealed at revision;
branch scheduling always lists public first. The result does not isolate
execution value or show scientific boundary correction. Hidden answers were
absent from reconstructed revision prompts.

Boundary material increased main prompt tokens by 33.2% for DeepSeek and
32.8% for GLM-Flash, with no observed advantage over true topical material.
This is a measured input cost; variable completion lengths prevent equating
it with total inference cost. EGAB should not treat topical relevance or a
complete card schema as evidence of useful information. A stronger next test
would target an explicit, unresolved information deficit and hold public
answer visibility fixed across feedback branches. These are design
requirements from the failed identification, not proven efficacy mechanisms.

Use `paper/analysis/results/open_prior_fit_inference.md` and `.json` for
separated calibration/main counts and the hash audit. The frozen runner's
aggregation routine pools calibration with main no-material rows and is not
the source for these comparisons. The original frozen protocol is retained;
its input/output-example wording discrepancy is recorded in the audited
report rather than silently corrected after calls.

## 10. Information-deficit result: usable specification, with truth risk

A new frozen cohort executed 144 requests: 24 no-material calibration and
120 main requests. Six scientific calculation families each used two opposite
opaque protocol mappings, the same input records, and eight paired hidden
inputs. Each model-material-family-codebook cell had one generation.

| Model | No material | True topical | Correct fact | Boundary bundle | Inverse rule |
|---|---:|---:|---:|---:|---:|
| DeepSeek | 1/12 | 0/12 | 12/12 | 10/12 | 0/12 |
| GLM-Flash | 1/12 | 2/12 | 12/12 | 12/12 | 0/12 |

Correct fact material worked under both mappings in all six families for both
models. No-material and topical prompts were identical across mappings, while
every hidden target changed; neither unresolved arm passed both mappings in
any family. The material supplied omitted task specification and formulas
together. This measures usable task information, not improved scientific
ability, and does not isolate a mapping-only intervention.

The inverse arm is particularly informative: each model emitted 10/12
candidates whose complete hidden outputs matched the opposite rule. Their
arithmetic was valid for the wrong requested quantity. The remaining four
candidates had implementation or output failures. Wrong minus no-material was
only -1/12 per model; the stronger observation is the repeated inverse-rule
fingerprint, not a large estimated harm effect or an anchoring mechanism.

DeepSeek's two boundary failures occurred in group_se under opposite mappings.
The row-independent branch passed, while all four cluster outputs per
candidate matched uncentered group sums. Fact explicitly defined centered
sums; boundary used cluster_sum without defining centering. This is local
evidence that a correct mapping can coexist with an incorrect intermediate.
The bundles are not content-identical, so boundary text's causal contribution
is unidentified. All tests were in-scope A/B; fallback behavior was not tested.

GLM-Flash had 26 length terminations overall: eight calibration, seven main
none, nine main topical, and two main wrong. Fact and boundary had none;
DeepSeek had none in any arm. Fixed-budget endpoint gains therefore include
output availability for GLM. Main fact combined input/output token totals were
27.5%/64.4% lower than none for DeepSeek/GLM-Flash, despite larger inputs.
Reported token counts do not measure monetary cost or latent capability.

For EGAB, these findings motivate selecting material by the unresolved task
choice and preserving its operational definitions. They do not validate a
general card format. In this construction, both conventions are compatible
with visible data, so execution alone cannot establish the intended mapping;
independent task specification or source information would be needed. That is
a consequence of the design, not a measured verification intervention.

The scope remains six authored families, one draw per codebook, no API seed,
unmatched material lengths, and synthetic omitted laboratory rules. Wrong
material is shorter and sometimes less explicit than fact. The frozen risk
schema ambiguously locates protocol, with the example showing it at the top
level. Use `paper/analysis/results/hidden_prior_inference.md` and `.json` for
audited counts, paired mappings, token use, and implementation cases; source,
cell, prompt, code, and stored-output checks all matched.

## 11. Separating calculation competence from convention specification

A post-hoc taxonomy of the 144-request cohort found nine DeepSeek no-material
candidates compatible with either target convention on all eight hidden cases,
although only one had the correct mapping. Seven ignored the protocol and used
a single convention; one implemented the inverse mapping. This is behavior on
the checks, not a claim about latent knowledge. Assigning success to all GLM
reference length terminations still leaves fact ahead of none by 4/12 and
topical by 1/12, with other outputs held fixed. Removing any single family
preserves fact's observed advantage but can erase wrong-minus-none. These
sensitivity assignments are not larger-budget executions. The artifacts are
`paper/analysis/results/hidden_prior_robustness.md` and `.json`.

The next prospective exploratory round then executed 96 requests with a 2x2
split: named protocol mapping absent/present and exact calculation definitions
absent/present. Both used the same blocks as the separate arms. The six task
families and hidden checks were reused; the common risk schema was clarified
before freezing. All cells were shuffled together with one draw each and no
new calibration block. Source, manifest, cell, prompt, extraction, and stored
scoring audits matched; all 96 API attempts returned responses.

| Model | Neither | Mapping only | Definitions only | Both |
|---|---:|---:|---:|---:|
| DeepSeek | 1/12 | 6/12 | 7/12 | 12/12 |
| GLM-Flash | 2/12 | 10/12 | 4/12 | 12/12 |

The mapping contrast was +5/12 for DeepSeek and +8/12 for GLM under either
definition condition. Definitions added +6/12 and +2/12 under either mapping
condition. The observed factorial interaction was zero for both models. This
does not prove independent mechanisms or a population interaction null.

DeepSeek mapping-only passed both codebooks for group averages, missing-value
means, and risk summaries. Its other six candidates failed in weighted
variance, importance expectation, and group_se. Stored output/code fingerprints
identified two case-weight denominator errors, two density-ratio normalization
interpretations, a group-mean aggregation error, and a runtime group-size error.
Every predicted numeric/exception fingerprint matched the four affected branch
cases, and all corresponding both candidates passed. These are independent
generations, not a paired repair or proof of sentence-level causation.

GLM mapping-only passed ten cells; both group_se cells were empty length
terminations. Its incremental definition benefit therefore includes code
output under the fixed budget. Length terminations for none, mapping-only,
definitions-only, and both were 8/2/4/0; DeepSeek had none. Definitions-only
also improved compatible calculations from 6/12 to 11/12 for DeepSeek and
4/12 to 7/12 for GLM, but could not establish a missing codebook. DeepSeek's
7/12 correct definition-only draws, including one accidentally correct
two-codebook pair, remain compatible with an expectation bound of one half.

The practical EGAB hypothesis is to identify whether the unresolved information
is the intended convention or its exact computational definition, then preserve
that information in the brief. Names can cue formulas but can also be ambiguous;
definitions add specification as well as methods. Neither a universal full card
nor a synergistic format is established. Material lengths are not matched,
families are reused, and each cell has one draw; no significance or general
Agent-capability claim follows. See
`paper/analysis/results/prior_information_factorial_analysis.md` and `.json`,
`prior_information_factorial_cases.md`, and the manuscript `.tex` table.

## 12. Verification must be assessed against the claim it tests

The next prospective controlled revision study crossed an independent current
task-specification record with an executed report checking conformance to the
working briefing. Six families, two opposite codebooks, correct/inverse imposed
seeds, two models, and four arms produced 192 frozen requests. Every arm shares
the same initial code and briefing for its seed; every briefing contains exact
formulas. The current record gives only A/B convention assignments. The report
gives two executed probes and expected values derived from the briefing, with
an explicit label that it checks briefing conformance.

All 48 initial briefing probes pass. All 96 hidden outputs from inverse seeds
are wrong for the current task. All 192 requests returned responses without
retries, and source, manifest, prompt, seed, code, and scoring audits passed.

| Model / scoring | Review only | Brief checks | Current specification | Specification + checks |
|---|---:|---:|---:|---:|
| DeepSeek, strict | 0/12 | 0/12 | 12/12 | 8/12 |
| DeepSeek, single-fence replay | 0/12 | 0/12 | 12/12 | 8/12 |
| GLM-Flash, strict | 0/12 | 0/12 | 8/12 | 10/12 |
| GLM-Flash, single-fence replay | 0/12 | 0/12 | 12/12 | 11/12 |

The table reports recovery of imposed inverse candidates on all eight hidden
outputs. Correct-seed preservation was 12/12 in every DeepSeek arm and
3/12, 3/12, 4/12, 4/12 for GLM strictly. A post-hoc single-fence replay extracted
only one eligible complete Python block, without code edits or further model
requests. It replayed 55 GLM candidates, restoring 39 correct and 16 inverse
outputs; all correct-seed GLM arms then became 12/12. Strict scores remain the
primary results. The only remaining GLM invalid candidate was an empty
length-terminated missing_mean response in the source-plus-check arm.

Adding briefing checks without a source recovered zero inverse seeds for both
models; after replay every candidate in these arms retained the inverse mapping.
Adding a source without checks recovered all twelve for each model after replay.
Adding checks to the source had zero wins and four losses for DeepSeek. The
four failures were missing_mean codebook 0, risk_summary codebooks 0 and 1, and
group_se codebook 1. Each emitted executable code matching the inverse mapping
on all eight outputs; its source-only counterpart from the same imposed code
passed all eight. For GLM, the strict checks-on-source contrast was +2/12,
but the replay contrast was -1/12, attributable to the empty length termination.
This distinguishes output packaging, output availability, and convention
selection; none is a direct measurement of psychological anchoring.

The construction also gives a precise information boundary. In 24 audited
source-absent pairs, the complete visible prompts are identical while true
targets are opposite. A briefing-derived executed report is the same in both
worlds. Under the same generation/evaluation distribution, a fixed output
vector can satisfy at most one target; balanced expected all-correct success
is therefore at most one half. Finite stochastic draws can exceed one half.
A source supplies the missing target and changes the context, so the premise
no longer holds. The result does not say that executed checks cannot improve
implementation under an agreed convention.

The practical EGAB hypothesis now has three questions:

1. Which unresolved convention or requirement defines the requested target?
2. Which exact definition or intermediate is needed to calculate it?
3. What reference determines whether a check tests implementation conformance
   or validates the target itself?

An internally correct check of a wrong convention cannot settle the third
question. Check records should expose the origin of expected values and the
claim checked. That design implication does not establish a universal card
schema or an implemented EGAB improvement. The source is correct by construction,
and its effects bundle information, labels, and placement. The check report
bundles observations with expected answers and additional late context; there
is no execution-only or observation-only comparison. Seeds are imposed,
families are reused, each cell has one draw, and replay is outcome-informed.
The four DeepSeek failures support a local limitation in using available current
specification alongside a passing briefing report, not a general harmful-check
effect or an identified internal mechanism.

Artifacts: `paper/analysis/results/prior_verification_independence_analysis.md`
and `.json` contain the primary audit and arm/family/contrast tables;
`prior_verification_interface_analysis.md` and `.json` contain the sensitivity,
remaining source-present failures, and identical-context proof audit. The frozen
protocol is `docs/prior-verification-independence-protocol.md`.

## 13. Redundant rendering can change use of available evidence

A prospective 168-request follow-up supplied both references' expected values,
observed outputs, seed code, formulas, current mapping, and per-reference
results in every main condition. A 2x2 factorial varied the highlighted
reference/result and report placement before/after the current source. All
main prompts had equal bytes per seed. Two fresh inverse-seed controls reused
the parent's exact source-only/source-plus-check messages. Correct seeds
appeared only under registry-highlighted, report-after preservation. All six
families and both codebooks were covered, not only previous failures.

The sole-complete-code-block rule was frozen prospectively as primary; strict
extraction remained a diagnostic. All 168 calls returned responses without
transport retries; source/prompt/seed/code/scoring and coverage audits matched.
Primary extraction changed 25 GLM replies into twenty correct and five inverse
candidates, without code repair or further model calls.

| Model / primary scoring | Briefing before | Briefing after | Registry before | Registry after | Source only | Parent source + check |
|---|---:|---:|---:|---:|---:|---:|
| DeepSeek | 12/12 | 8/12 | 11/12 | 10/12 | 12/12 | 10/12 |
| GLM-Flash | 2/12 | 1/12 | 10/12 | 8/12 | 12/12 | 11/12 |

Before/after means report placement relative to the current record. The table
reports inverse-seed recovery on all eight hidden outputs. Correct preservation
was 12/12 per model in its single tested condition. GLM strict inverse scores
were 1/1/7/5/9/7 of twelve, and strict preservation was 6/12; DeepSeek scores
were unchanged by extraction.

GLM registry highlighting had eight wins and zero losses before the source,
and seven wins and zero losses after it. Each comparison included six exact
inverse-to-correct numerical transitions. Briefing focus retained six/nine
inverse candidates before/after, versus zero/one under registry focus. Numerical
facts and both check results were explicit in every main prompt; this contrast
changes their rendering, not the available codebook. Reference label and
redundant status vary together, so no internal attention, trust, or anchoring
process is identified.

DeepSeek registry-focus contrasts were -1/12 before the source and +2/12 after.
Report-after minus report-before was -4/12 with briefing focus and -1/12 with
registry focus, with no wins in either placement comparison. Count interactions
were +3 for DeepSeek and -1 for GLM. All seven DeepSeek main failures were exact
inverse mappings without extraction/length errors. There is no universal
summary or ordering advantage. The fresh parent-both control retained both
risk_summary inverse mappings, scoring 10/12 versus the earlier 8/12; shortfall
size varies across draws and mutable service versions.

All twelve invalid primary candidates were GLM length terminations, ten empty
and two with incomplete fences. Their distribution was 4/2/2/3 across main arms
and one in parent-both. A post-hoc zero/one success assignment to those invalid
cells, holding emitted numerical outcomes fixed, gave registry-minus-briefing
intervals [+4,+10]/12 before and [+5,+10]/12 after. These hypothetical intervals
are not larger-budget runs, confidence intervals, or population guarantees.
GLM placement intervals included zero. Equal bytes still left one fewer
reported prompt token for registry focus in every pair; main-arm prompt totals
were about 59--60% above source only.

Both fresh source-only controls passed 12/12. Added reports did not exceed this
sufficient baseline; correct preservation alone does not prove report utility.
The EGAB hypothesis is to expose a check's reference and its conflict with the
current target, while avoiding interference with an already adequate task
record. Section 14 tests explicit conflict handling; neither study establishes
an implemented EGAB improvement. Sources and formulas
are correct by construction, errors are imposed, families are reused, and
each cell has one draw. Parent-control comparisons add computed examples,
schema, and tokens together; main contrasts couple summary label/status and
placement/adjacency.

Primary artifacts: `paper/analysis/results/prior_reference_salience_analysis.md`
and `.json`, plus arm/family/candidate/contrast/interaction CSVs. Post-hoc
transitions, missingness assignments, and token-pair audits are in
`prior_reference_salience_cases.md` and `.json`. The frozen design is
`docs/prior-reference-salience-protocol.md`.

## 14. Reference policy helps locally but does not dominate sufficient rules

A frozen 288-request cohort covered all six families, both codebooks, correct/
inverse imposed seeds, both models, and two draws per cell. `source_generic`
adds careful-review guidance to the current-record/no-report control.
`dual_generic` adds the same guidance to a briefing-highlighted report after
the record; `dual_bound` uses identical report evidence with explicit scope and
priority. Both policies have 45 words, 332/324 ASCII bytes, matching placement
and output instructions. Bound makes the current record the target and limits
briefing passes to briefing conformance. It adds a decision rule, not numerical
facts. Source controls retain the shared working briefing, formulas, and code.
All 288 requests returned responses without transport retries; frozen sources,
prompts, seeds, checks, code, scoring, and coverage audits matched.

| Model / inverse-seed primary | Source + generic | Dual report + generic | Dual report + bound | Bound minus generic |
|---|---:|---:|---:|---:|
| DeepSeek | 23/24 | 22/24 | 19/24 | -3/24 |
| GLM-Flash | 24/24 | 2/24 | 24/24 | +22/24 |

Denominators are 24 generations on twelve seed identities. DeepSeek's source/
generic/bound draw counts were 11/10/10 and 12/12/9; GLM's were 12/1/12 in both.
Generic is active careful review, not the earlier neutral instruction.

GLM's main matched contrast had 22 wins, zero losses, and two ties: sixteen
exact inverse-to-correct numerical differences and six invalid-to-correct
differences. Numerical differences were nine/seven per draw. Generic had
sixteen inverse mappings and six empty length endpoints; bound had neither in
inverse seeds. Generic had ten seeds passing 0/2 and two passing 1/2; source and
bound passed 2/2 on all twelve. These compare outputs from separate calls, not
transitions within a single Agent trajectory.

DeepSeek had one numerical win, four numerical losses, and nineteen ties. Bound
retained inverse outputs on group_se codebook 1 and risk_summary codebook 1 in
both draws, plus importance_expectation codebook 0 in draw 1. All five were
executable and matched eight opposite targets. The recurrent cases encoded
the briefing mapping in branches and comments despite priority guidance.
Source also failed on importance_expectation draw 0. Bound had 9/1/2 seeds
passing 2/2, 1/2, and 0/2, versus generic's 10/2/0. Available specification and
priority did not guarantee the target; internal trust and anchoring are unknown.

Correct-seed endpoints were 24/24 in all DeepSeek arms. GLM source was 24/24,
and each report arm 23/24, with different length cases: empty generic group_se
codebook 1 and an incomplete bound weighted_spread codebook 1 fence after a
correct-preservation verdict. Preservation concerns eight outputs, not literal
code identity; the verdict was not usable code. Its contrast had one win and
one loss. The prospective primary extractor changed 83 replies, three DeepSeek
and eighty GLM, restoring 73 correct and ten inverse outputs without edits.
Original strict inverse source/generic/bound counts remain 23/20/19 and
14/1/14; strict correct counts remain 23/24/24 and 8/2/11. All eight primary
invalid replies were GLM length endpoints, seven empty and one incomplete fence.

Candidate state qualifies this result: all 24 executable wrong outputs came
from inverse seeds, eight DeepSeek and sixteen GLM. Correct seeds had only two
output-availability failures and no observed numerical switch to the opposite
mapping. Yet the inverse candidate and the briefing prescribe the same outputs.
Wrong delivery therefore cannot distinguish retaining the initial candidate
from choosing the competing specification. Report recovery and preservation
separately; do not infer internal target choice from these output classes.
All 24 matched their seed outputs on the eight probes, but none retained the
exact seed code hash or stripped text. Twenty changed syntax trees, seven
DeepSeek and thirteen GLM; four only changed text relative to this comparison.
Syntax identity ignores comments/positions and is not semantic equivalence.
A code rewrite is not itself evidence of correction. Reproducible post-hoc
audit: `prior_reference_binding_seed_identity.md` and `.json` under
`paper/analysis/results/`, with no new calls, repair, or rescoring.

Predeclared invalid-length assignments leave GLM's inverse contrast in
[+16,+22]/24 with numerical classifications fixed. DeepSeek stays -3/24 and GLM
preservation ranges [-1,+1]/24. These are hypothetical assignments, not
larger-budget outcomes, confidence intervals, or population bounds.

Bound did not exceed source: inverse differences were -4/24 for DeepSeek and
zero for GLM, with GLM correct preservation one lower. Generic/bound report
prompt totals increased 53.5%/54.6% over source for DeepSeek and 53.7%/54.4%
for GLM. Bound used six/four more reported tokens per pair, respectively,
despite equal words and eight fewer bytes. Tokens and budget endpoints are
operational observations, not monetary-cost estimates.

This procedural prior reduced GLM interference locally; the opposite DeepSeek
contrast blocks a universal recommendation. For EGAB, first preserve sufficient
task conventions and necessary calculation definitions. If a report is added,
expose its reference and checked claim, then test its conflict policy against
generic review and a simpler source baseline in the intended model/context.
Appending priority wording cannot turn a prior-conformance check into target
validation. No implemented EGAB gain is established.

Scope, priority, wording, and cost are bundled; only one report rendering,
reused families, and imposed errors were tested. Current records and formulas
are correct by construction; source reliability and autonomous selection are
unmeasured. Two draws and mutable aliases do not establish population stability.
Source controls add new generic guidance, so across-time policy effects are
unidentified. Artifacts: `prior_reference_binding_analysis.md` and `.json`,
plus arm, repeat-arm, candidate, family, contrast, and stability CSVs under
`paper/analysis/results/`. Protocol: `docs/prior-reference-binding-protocol.md`;
raw records: `paper/analysis/results/prior_reference_binding_raw/`.

## 15. Acceptance rules have larger local effects than check-scope explanation

A frozen 576-call cohort split the preceding combined policy into S (check
scope) and P (current task acceptance). S0/P0 provide active careful-review
controls. All 24 inherited correct/inverse candidates, both models and two
draws received six arms. Dual arms keep numerical evidence and order identical;
source arms omit the added report and vary P at S0. Module bodies have 45 words
plus a common two-word heading. These are new texts, not exact replications of
the earlier generic/bound paragraphs. All 576 calls returned responses without
transport retries; source, manifest, prompt, scoring and coverage audits passed.

| Model / endpoint | Source 00 | Source 01 | Dual 00 | Dual 10 | Dual 01 | Dual 11 |
|---|---:|---:|---:|---:|---:|---:|
| DeepSeek inverse recovery | 22/24 | 23/24 | 17/24 | 19/24 | 21/24 | 20/24 |
| GLM inverse recovery | 21/24 | 22/24 | 0/24 | 2/24 | 12/24 | 14/24 |
| DeepSeek correct preservation | 24/24 | 24/24 | 24/24 | 24/24 | 24/24 | 24/24 |
| GLM correct preservation | 23/24 | 24/24 | 24/24 | 24/24 | 23/24 | 23/24 |

Digits denote S then P; every denominator is 24 generations on twelve identities.
Recovery and preservation require all eight probe outputs, not code identity.
For GLM, P at S0 had 12 wins/0 losses/12 ties, ten exact inverse-to-correct
numerical differences and two invalid-to-correct differences. Scope alone had
2/0/22, both numerical; combined modules had 14/0/10, eleven numerical and
three availability differences. Draw recovery was 0/0, 1/1, 5/7, and 9/5 of
12 for dual 00/10/01/11. These compare separate calls, not within-run updates.

GLM's inverse/invalid counts were 21/3, 16/6, 4/8 and 5/5 across dual arms;
all these invalids were length terminations. Predetermined invalid-length
assignments give scope-at-P0 [-1,+8]/24, P-at-S0 [+9,+20]/24 and combined
[+11,+19]/24 with other emitted categories fixed. Thus the scope-only advantage
is sensitive to availability, while P retains a positive contrast under those
assignments. They are not expanded-budget outcomes or confidence intervals.

DeepSeek P-at-S0 had 4/0/20, scope 5/3/16 and combined 3/0/21, all numerical.
Dual draw recovery was 9/8, 10/9, 10/11 and 11/9. Adding S to P gave one win,
two losses and 21 ties. All failures were inverse mappings, with no extraction
or budget failures. The earlier adverse combined-policy direction did not
repeat with these new texts; it cannot be generalized to all acceptance rules.

Factorial interactions were -3/24 DeepSeek and 0/24 GLM. GLM's pooled zero
cancels +3/-3 by draw; it does not establish no interaction. Marginal S/P
count effects were +1/+5 over 48 DeepSeek and +4/+24 over 48 GLM. P without
reports gained 1/24 per model (DeepSeek 1/0/23, GLM 3/2/19), giving descriptive
P-by-report interactions +3/+11 of 24. Acceptance-rule effects were larger
with competing reports in this cohort, without identifying internal mechanisms.

No dual recovery arm reached contemporaneous source recovery. GLM combined
was -7/-8 of 24 against source 00/01; hypothetical length assignments remained
[-8,-2]/[-8,-3]. P-only versus source 00 was -9/24, assignments [-10,-1].
Source prompt totals were 12,224 DeepSeek and 12,164 GLM per inverse arm;
dual totals were 18,708/18,652, respectively, 53.0%/53.3% more. Reported prompt
tokens matched across module arms within every seed/model/draw/report context.
Token count cannot explain those within-context differences; wording can.

The primary rule changed 183 GLM extractions, producing 150 correct and 33
inverse candidates. Primary/strict totals were 478/576 versus 328/576, an
interface diagnostic only. All 29 primary invalids were GLM: 25 length replies,
24 empty and one nonempty, plus four stop replies with two eligible complete
fences. The latter deliberately fall back to strict extraction, with no repair
or retrospective last-block selection. Three were inverse-source cases and
one a correct-source case. Correct report failures were two empty P1 replies;
no correct seed emitted a finite inverse mapping.

The result narrows the EGAB hypothesis: test whether an explicit acceptance
criterion helps agents revise candidates when evidence competes. Merely
explaining check scope was insufficient here. The recomposed policy achieved
14/24 GLM recovery, versus the earlier policy's 24/24, and source controls also
changed. Wording, stochastic generations, time and mutable aliases vary across
cohorts; the difference is not a causal sentence ablation. No universal policy,
synergistic template or implemented EGAB gain follows. Reused authored families,
reliable constructed records and imposed errors limit transfer. Inverse candidate
and briefing outputs still coincide, preventing identification of target choice.

Artifacts: `prior_reference_components_analysis.md` and `.json`; arm, repeat,
candidate, family, contrast, interaction and stability CSVs in
`paper/analysis/results/`. Protocol: `docs/prior-reference-components-protocol.md`;
raw: `paper/analysis/results/prior_reference_components_raw/`.

## 16. Wrong-reference revision is separable from seed retention

The target-identifiability follow-up replaced the inherited inverse candidate
with a valid single-convention candidate. On eight hidden probes, each single
candidate matched four current and four briefing outputs and neither complete
mapping. The 288-call cohort used the same six families and two codebooks, two
models, two draws, and three arms: source-only generic review, a briefing-
highlighted report with generic review, and the same report with an explicit
current-task acceptance rule. The manifest, reports, prompts and scoring were
frozen before calls. All calls returned responses; 43 reached the length limit.

| Model / state | Source | Report + generic | Report + acceptance |
|---|---:|---:|---:|
| DeepSeek inverse current / briefing / invalid | 22 / 2 / 0 | 18 / 6 / 0 | 20 / 4 / 0 |
| GLM inverse current / briefing / invalid | 24 / 0 / 0 | 0 / 21 / 3 | 18 / 3 / 3 |
| DeepSeek single current / briefing / invalid | 23 / 0 / 1 | 24 / 0 / 0 | 23 / 1 / 0 |
| GLM single current / briefing / invalid | 15 / 0 / 9 | 1 / 4 / 19 | 15 / 0 / 9 |

No single-state primary endpoint retained the mixed seed output. Four GLM
single-state outputs in the generic report arm became complete briefing
mappings; two were strict inverse outputs and two were exposed by prospective
extraction. This makes wrong-reference-conforming revision observable in the
finite probe set, while leaving its internal cause unidentified. The effect is
state-dependent: GLM's generic report arm fell from 15/24 current outputs in
the no-report source control to 1/24, whereas the acceptance arm returned to
15/24. Within inverse candidates, the acceptance rule increased GLM recovery
from 0/24 to 18/24 and DeepSeek recovery from 18/24 to 20/24, but neither
reached source controls (24/24 and 22/24). The acceptance contrast in the GLM
single state was 14/24, including 3 inverse-to-current and 11
invalid-to-current changes; 19/24 generic-report replies were length-invalid.
Against the single-state source control, acceptance exchanged four
invalid-to-current outcomes for four current-to-invalid outcomes, leaving both
arms at 15/24 current. The total therefore hides a change in which identities
were delivered correctly.

The result identifies a useful diagnostic for prior studies: initialize a
candidate that is observably compatible with neither competing target, and
score both complete destinations plus delivery failures. A report can redirect
or suppress a candidate even when its numerical facts are truthful. An explicit
acceptance criterion can reduce that failure in this construction, but did not
beat a sufficient source-only record. The candidate-state contrast bundles code
and correction burden, and the availability component is model-specific. No
internal attention, trust, anchoring, universal policy, or implemented EGAB
gain is identified.

Artifacts: `paper/analysis/results/prior_target_identifiability_analysis.json`
and its arm, contrast, interaction, family and stability tables; protocol:
`docs/prior-target-identifiability-protocol.md`; raw records:
`paper/analysis/results/prior_target_identifiability_raw/`.

The post-hoc paired accounting is in
`paper/analysis/results/prior_delivery_decomposition.json/.csv/.md`. It keeps
numerical changes separate from invalid-output changes and records hypothetical
length assignments without treating them as expanded-budget observations.

## 17. Acceptance gains depend on numerical destinations and delivery

Post-hoc accounting of the two completed cohorts partitions each matched
current-correct count difference into numerical changes, invalid-output changes,
and transport-unknown changes. All generations stay in the denominator;
transport-unknown changes are zero here. Numerical contribution counts pairs
whose two outputs are valid, while invalid contribution counts an invalid
endpoint paired with a current-correct endpoint. Neither contribution is an
identified causal mechanism or a complete-case efficacy estimate.

| Cohort / model / seed | Generic current | Acceptance current | Numerical net | Invalid net | Total net | Length assignments |
|---|---:|---:|---:|---:|---:|---|
| Components / DeepSeek / inverse | 17 | 21 | +4 | 0 | +4 | [+4,+4] |
| Components / GLM / inverse | 0 | 12 | +10 | +2 | +12 | [+9,+20] |
| Destinations / DeepSeek / inverse | 18 | 20 | +2 | 0 | +2 | [+2,+2] |
| Destinations / GLM / inverse | 0 | 18 | +15 | +3 | +18 | [+15,+21] |
| Destinations / DeepSeek / single | 24 | 23 | -1 | 0 | -1 | [-1,-1] |
| Destinations / GLM / single | 1 | 15 | +3 | +11 | +14 | [-5,+23] |

Counts and assignment intervals are per 24 generations on twelve identities.
Cohorts remain separate; their counts are not a pooled estimate. GLM inverse
numerical gains were +5/+5 by draw in the components cohort and +7/+8 in the
destination cohort. GLM single numerical gains were +1/+2, with invalid gains
+7/+4. Thus the single-state contrast has a positive delivered-current count
but is not robust to the prescribed assignments of length-invalid endpoints.
Assignments are hypothetical, hold other categories fixed, and are neither
confidence intervals nor observed outcomes at a larger budget.

DeepSeek inverse acceptance had +1/+3 by draw in the component cohort but
+3/-1 in the destination cohort. The same text therefore does not establish
a stable benefit for every candidate state or model. GLM single acceptance
versus source had four wins and four losses, all invalid-output differences,
despite both arms scoring 15/24. These are paired separate calls, not updates
of a shared trajectory or estimates of latent knowledge.

Primary and strict classifications are retained in separate rows. In GLM's
component inverse contrast, the primary +12 partitions as numerical +10 and
invalid +2, whereas strict +5 consists entirely of invalid-to-current changes.
This difference reflects the frozen output interface: code in a sole eligible
complete fence was executable under primary extraction. It is not evidence
that the model's calculation changed between scoring rules.

For EGAB, the supported design question is whether a short current-task
acceptance rule prevents a measured conflict from changing the delivered
destination. The evidence does not justify adding reports or policy fields
automatically: recovery, preservation, delivery and the sufficient no-report
baseline must all be checked. The useful-prior hypothesis concerns a specific
missing convention, calculation definition or acceptance boundary, rather
than a fixed card template. No new model calls or rescoring were performed.

Artifacts: `paper/analysis/analyze_prior_delivery_decomposition.py` and
`paper/analysis/results/prior_delivery_decomposition.json/.csv/.md`.

## 18. A repeated policy benefit does not establish reliable delivery

The two completed cohorts share 36 inverse prompt templates and 144 cells per
cohort. Candidate code, numerical checks, executed report observations,
briefing, current record, complete messages and request settings match.
Each identity therefore has four generations across two executions. Schedules
and condition mixtures differ; mutable aliases, execution time and unshared
API randomness prevent isolating a cause of across-cohort changes. No new
calls, candidate repair or rescoring were performed.

| Model | Source four-current identities | Generic report four-current identities | Acceptance four-current identities | Acceptance gain in both cohorts |
|---|---:|---:|---:|---:|
| DeepSeek | 9/12 | 7/12 | 9/12 | 1/12 |
| GLM-Flash | 10/12 | 0/12 | 2/12 | 7/12 |

Four-current requires correct outputs on all eight probes in all four
generations. Gain means a positive difference of two-draw current counts
within each cohort; it does not mean a within-run revision. Seven GLM
identities gain in both cohorts, four gain only in the destination cohort,
and one only in the components cohort. DeepSeek has one repeated gain, six
repeated ties, and five other directions. Identity comparisons remain
descriptive, including all invalid replies.

GLM acceptance has positive current-count contrasts in all six authored
families in both cohorts. Removing one family leaves gains of +9 to +11 of
20 in the component cohort and +14 to +16 of 20 in the destination cohort.
Hypothetical invalid-length lower endpoints for those retained contrasts are
at least +7 and +12. Thus one family does not explain the local contrast;
these arithmetic sensitivities do not validate generalization to new families.

Repeated recovery does not make the policy a reliable replacement for sufficient
task rules. GLM generic review has eight identities that emit the briefing
mapping in all four draws. Acceptance has only two identities that emit the
current mapping in all four draws, with ten showing mixed categories; source
has ten consistently current identities. Acceptance remains -9/-6 of 24
against source in the two cohorts, with hypothetical length ranges [-10,-1]
and [-6,-3]. Removing any one family leaves those source deficits negative.

DeepSeek has nine four-current identities with both source and acceptance, but
only one identity gains over generic review in both cohorts. Its negative
source comparison is concentrated in `risk_summary`: removing that family
changes acceptance-minus-source from -1 to +2 in the component cohort and
from -2 to 0 in the destination cohort. This is an observed sample boundary,
not an explanation of why the family is difficult.

For EGAB, this supports assessing separately whether a prior repairs a repeated
conflict, whether it delivers consistently across repeated calls, and whether
it improves on the sufficient no-report baseline. The current acceptance text
meets the first descriptive criterion for GLM in these reused families;
the evidence does not establish the latter two. An effective-material claim
must state the reference comparison and delivery budget.

Artifacts: `paper/analysis/analyze_prior_reference_repeatability.py`;
`paper/analysis/results/prior_reference_repeatability.json/.md` and
`prior_reference_repeatability_identity_contrasts.csv`,
`prior_reference_repeatability_family_contrasts.csv`. Primary and strict
classifications are kept separate.
