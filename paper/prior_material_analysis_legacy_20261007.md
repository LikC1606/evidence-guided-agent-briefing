# When Does Prior Material Help an Agent?

## Target Information, Implementation, and Incremental Utility

### Abstract

Accurate prior material need not improve an agent: it may resolve the target,
realize a method, or redirect a choice without improving its endpoint. We
separate these roles in frozen code-generation, revision, feature-selection,
and model-search studies. Correct briefs raise agreement from 7/16 to 16/16
when a convention is omitted; explicit tasks already reach 16/16 without
material. Truthful checks against competing references can disrupt sufficient
current records. Scientific API repair reduces prediction MAE 38.21% for one
feature block but increases it 1.49% for another. Historical measurements
change feature choices, yet a simple rule matches the agent and small benefits
reverse across added populations. Full source comparisons modestly improve
DeepSeek search on twelve regression datasets but lose to fixed equal-budget
search. On eight additional targets, source-tied portfolios yield substantially
different target errors. In an EEG continuation, source records increase
aggregate error 2.00%/0.39% against no-material agents that already calibrate;
the sole complete implementation-plus-calibration comparison also loses.
In smartphone feature generation, physical-relation method material improves
DeepSeek native-coordinate macro F1 by 0.051653; the same method plus
applicability guidance loses 0.042013 against method alone. On unused official
test participants, these differences remain +0.029427/-0.040004 for the same
programs. On independently collected MotionSense recordings, new programs show
smaller method gains and extension losses; component packages and roughly
length-matched elaboration prevent a single-knowledge or length-only explanation.
GLM has sparse delivery and population-dependent gains.
These local contrasts identify benefits and failure boundaries for incremental prior value.
They do not establish a universally effective briefing format, causal internal
mechanism, or autonomous EGAB gain.

**Keywords:** language-model agents, prior material, task specification,
reference conflict, scientific workflows

## 1. Introduction

An agent may receive a document, a previous trajectory, an execution report, or
an expert brief before acting. Each can be accurate and relevant while failing
to improve the task. A document may describe the wrong laboratory convention.
A report may truthfully certify agreement with that document. An API example
may repair a feature extractor whose restored features hurt prediction.
Evaluating all three as added knowledge hides their different requirements.

An agent can know both omission and zero replacement without knowing which
missing-value convention a laboratory requests. After that fact is supplied,
a report evaluating the other convention can still interfere. Similarly, a
correct descriptor implementation need not improve prediction. The useful
question is which decision a material changes and whether that change adds
value beyond what the agent can already do.

We define prior material as information supplied before a decision that may
change the agent's action while preserving the legal action space. Feedback
from one action can become prior material for the next revision. Our study
covers code generation, code revision, a fixed representation choice, and
search in a fixed model registry.
It evaluates components of an agent workflow, rather than an autonomous
research system.

The study originated in evidence-guided agent briefing (EGAB). Instead of
assuming that a structured brief is intrinsically valuable, we examine three
observable boundaries: identifying the current target, realizing the proposed
method, and improving the endpoint. We also track whether an executable output
is delivered, because fewer invalid replies can resemble better reasoning.

Our contribution is a set of controlled distinctions and executable
counterexamples. A sufficiency crossover and revision-destination audit
separate missing target information, wrong-reference revision, and output
delivery. Scientific repair and transfer separate method realization from
endpoint utility. Equal-budget search, source-tie analysis, and EEG generation
then distinguish source-rule performance from incremental value to an agent.
Sensor feature generation adds a positive method-material comparison against
controls that already use elementary invariants, alongside a negative extension.
Together they show why relevance, source success, and implementation fidelity
cannot independently certify useful prior material. These are bounded
empirical contributions; the study does not introduce a validated prior
selector or a new memory architecture.

## 2. Related Work

Retrieval-augmented generation supplies external knowledge for
knowledge-intensive tasks [1]. ReAct connects information gathering with action
[2], and Reflexion stores feedback for later attempts [3]. These approaches
establish useful ways to obtain and reuse information. Our controlled studies
supply material directly and examine its decision role rather than retrieval
quality.

ExpeL extracts insights from successful and failed experiences and retrieves
successful trajectories for new tasks [4]. Agent Workflow Memory abstracts
experiences into reusable workflows and studies offline and online acquisition,
workflow abstraction, and descriptive formats [5]. DS-Agent retrieves expert
data-science cases, adjusts their ranking using execution feedback, and
evaluates both one-pass delivery and task-specific quality [21]. Prior
experience transfer and separating delivery from quality are established.
We ask whether the supplied information identifies the requested
target, whether its method is actually realized, and whether a simpler
selection rule achieves the same measured utility.

Self-Refine uses iterative self-feedback [6], while CRITIC obtains correction
signals through tools [7]. Intrinsic self-correction can fail without external
feedback [8]. A tool-produced check is valuable only relative to the reference
it evaluates. RARR distinguishes attribution from factual correctness [9];
our related distinction concerns an executed report that accurately evaluates
a competing convention.

MemGPT treats context as a managed resource [10], and Lost in the Middle shows
that relevant information can be used differently depending on position [11].
They motivate separating availability from use. Our later conflict reports
contain public observations that distinguish the two targets, so those
experiments test use of available evidence rather than missing information.
They do not identify internal attention, trust, or anchoring.

Recent Memory Transfer Learning studies memory forms across coding domains and
explicitly diagnoses domain-mismatched anchoring and false validation confidence
[14]. Evaluating AGENTS.md tests repository context on real coding tasks,
including changes in exploration, success and inference cost [15]. Thus memory
transfer, context harm and verification are established research subjects.
Our diagnostic contrasts concern information retained before specific decisions
and endpoints after shared target feedback, not a generic novelty claim for
memory or context. The later model-search study uses encoded PMLB regression
data [16] with custom group splits and scoring, not official benchmark results.

Auto-sklearn 2.0 constructs portfolios from source performance matrices and
uses dataset metadata for policy selection [17]. Candidate complementarity
and metadata-based algorithm selection are therefore established methods.
Our follow-up supplies a source-only portfolio to the LLM and compares its
incremental endpoint value with reports and the same deterministic rule under
shared target feedback; it does not claim a new portfolio algorithm.

The scientific task uses the bulk-modulus data distributed with Matbench [12].
Our composition-group splits and fixed forests are development evaluations,
not official Matbench folds or benchmark submissions. The sufficiency study
adapts four operations from an earlier DS-1000 audit [13] into authored paired
contracts; its numbers are not DS-1000 benchmark accuracy.

The sensor study uses UCI HAR smartphone recordings [18]. Vector lengths,
temporal differences and angles are established orientation-invariant activity
representations [19]. We test text-guided feature-program construction; neither
those representations nor artificially rotating recorded signals is our novelty.
MotionSense [20] adds independently collected iPhone recordings; this is
within-domain dataset replication, not a new scientific domain.

## 3. What Information Does a Decision Need?

For a material P, the evaluation question is the endpoint difference between
otherwise comparable decisions with and without P, under the same task and
budget. Endpoint quality, delivery, and costs should be reported separately.
We use this as an organizing question, not a fitted utility model.

**Target information.** A convention or objective says what outcome counts as
correct. If the entire visible context is identical under two incompatible
targets, a policy using only that context cannot reliably identify both.
Formally, if their successful output sets are disjoint and the output
distribution is shared, their success probabilities sum to at most one.
A fixed convention guess can therefore be valid computation without target
identification. This elementary information boundary motivates the
counterbalanced contracts; it is not a new theoretical result.

**Implementation information.** A formula or supported API example says how
to realize an action. Its success requires inspecting the resulting program
or values, not merely seeing that the API was mentioned. A repair may
remove a swallowed exception, change several feature blocks, or compute values
that never enter prediction. These are different outcomes.

**Utility information.** A comparative measurement supports choosing one
realized method over another. API validity alone supplies no evidence about
prediction error. A historical validation result may supply such evidence, but
its value depends on transfer to the current task and on what the agent would
already choose without it.

**Delivery.** Every role depends on receiving an evaluable artifact. We keep
invalid outputs in planned denominators. In revision, we additionally classify
valid programs by their current, competing, or other numerical destination.
An invalid-to-current difference measures delivery recovery; a
competing-to-current difference measures changed numerical behavior. Neither
is a within-run account of a model's reasoning.

These distinctions yield three questions: which content resolves an omitted
task fact; how conflicting references affect revision when the fact is already
available; and whether successful implementation and historical utility
evidence improve the endpoint after current-task feedback.

### 3.1 From prior content to a decision

A useful diagnostic chain is:

```text
prior gap -> decision leverage -> executable check -> reversible update
```

A gap may concern missing information or failure to apply an available fact.
Decision leverage means changing a legal action, candidate set, or revision
criterion. A check must distinguish the consequential alternatives using
public evidence, rather than merely reproduce source success. A reversible
update retains alternatives when a recommendation fails its check.

This is an organizing hypothesis, not a demonstrated necessary-and-sufficient
test or a novelty claim for verification and fallback. Prompt-present reminders
can help, and one-shot guidance can work without feedback. The experiments
locally test supplementation, reference interference, realization, and utility;
they do not isolate every link or validate an automatic selector.

The actionable prediction is a material-by-decision interaction: adding a
needed convention should differ from recommending a method the control already
implements or improves upon. Headroom bounds potential benefit without
predicting it. Budgeted value must also account for harm to sufficient
solutions, delivery, and the cost of context or restricted search. Logged
tokens alone do not identify those costs or establish net savings.

## 4. Experimental Design

### 4.1 Generation and revision contracts

Six authored scalar families each have two conventions selected by opaque
labels A and B. Two reversed codebooks give twelve family-codebook identities
per model; eight hidden probes evaluate each candidate under both labels.

A 96-request factorial crosses the mapping with calculation definitions.
The combined arm reuses the exact blocks; definitions do not supply the mapping.
A shared schema clarification precedes freezing, so earlier information-deficit
controls remain separate.

A second 96-request crossover uses four data-processing operations:
row/column-major flattening, row/column scaling, CSR/COO output, and
strict/non-strict minima. It crosses two target conventions, missing/complete
task surfaces, no/correct/wrong brief, and two unseeded draws. Only the
convention sentence changes between task surfaces. Briefs state the convention
without algorithmic code. Every arm shares a current-task-over-brief priority
instruction. When the convention is missing, agreement with an assigned target
is a diagnostic of supplementation, not correctness on a fully specified task.

The 288-request revision study crosses two models, twelve identities, two
candidate states, three review conditions, and two draws. An inverse candidate
implements the competing briefing. A mixed candidate uses one canonical
convention for both labels: it agrees with four of eight outputs from each
reference but with neither full mapping. A complete competing mapping emitted
from this mixed candidate is therefore observably different from retaining it.

No-report retains the sufficient current record, briefing, formulas, and
candidate. Report adds truthful observations and expectations from both
references, with a briefing-highlighted summary. Acceptance adds a current-task
acceptance criterion to identical numerical evidence. An active control matches
its word count and reported prompt-token count. These exact text contrasts do
not identify general mechanisms of report authority.

### 4.2 Scientific repair and transfer

Scientific programs produce features for log10 bulk-modulus prediction.
The repair cohort uses three previously observed program states on a fixed
1,500/256/512 train/validation/final split with composition-group separation.
A broken composition constructor, a broken neighbor helper, and a working
feature program were selected before the cohort. Four arms supply no material
(N), saved execution diagnosis (D), supported API examples (R), or both (DR),
with two draws per state: 24 requests.

Replies supply exact JSON string edits anywhere in the program. Invalid patches
and programs remain in the denominator. The shared harness uses one CPU,
training-only median imputation, and a fixed 200-tree random forest. Identical
programs reuse saved predictions; replies are not independent prediction fits.

A separate transfer study fixes two realized pipelines and asks the agent
whether to include or zero-mask a named block: 132 composition columns in
165 columns, or three neighbor columns in 152. Both choices are preimplemented
and preserve width and all other columns. Masks still change available forest
split candidates. The agent selects; it does not write or test code.

The new 1,500/256/512 cohort excludes the preceding cohort's composition groups
and source indices, without prototype or domain separation. N and R are crossed
with source-validation measurements (E), giving N/R/E/RE. Four draws per block
and arm, with reversed option labels, give 32 requests.

Twelve fixed predictors cover include/omit, two blocks, and forest seeds
42 (primary), 73, and 101. The design precedes fitting; predictors and payloads
precede choices; new validation and final metrics are calculated after all
choices. No new-cohort metric or source final score enters a payload.
A deterministic comparator chooses the lower source-validation MAE.

Two further disjoint composition cohorts use the same programs, masks, and
three seeds: 24 additional fits without model calls. Predictions precede
scoring. Historical and current-validation rules differ in available target
feedback. Intervals use 2,000 final-composition bootstrap samples conditional
on fixed models; first-transfer intervals are retrospective. Seeds are
sensitivity checks, not independent tasks.

### 4.3 Cross-dataset search under a fixed validation budget

Four source and twelve target regression datasets from a fixed PMLB commit
precede fitting and outcome inspection. Sources have one split and targets two;
identical full-feature rows stay together in 60/20/20 train/validation/final
group allocations. Five fixed pipelines (ridge, RBF SVR, random forest,
ExtraTrees, histogram gradient boosting) use train-only median imputation;
140 predictors precede all requests. The objective is MAE divided by training
target standard deviation. Target final scoring follows all agent decisions.

Each episode shares a ridge validation baseline, exactly two new candidate
validation opportunities, and a final choice among evaluated methods. N has no
source report; W retains each source's validation winner; F retains its full
comparison table, including the W records. Content and length differ. Two
models, twelve targets, two splits, three arms and two draws give 288 episodes
and 864 requests. Invalid proposals consume an opportunity. Strict JSON,
8192-token ceilings, disabled-thinking requests and one attempt apply throughout.
The sources' winners are hist, hist, ridge, ridge. Prespecified fixed-search,
source-vote and source-mean rules have the same ridge baseline and two checks,
then select the target-validation minimum. Table S5 lists targets; related
insurance tasks receive a collapsed-mean sensitivity analysis.

An additional frozen study uses eight new sources and eight new targets,
120 predictors, 256 episodes and 768 requests under the same registry,
group-split rule and two-check budget. C reports source-only candidate pairs
conditioned on the median source feature count (12): `svr+extra` for compact
and `extra+hist` for wide tasks. The pair minimizes source validation error
after including the ridge baseline; registry order breaks exact ties.
C retains all pair comparisons and a transfer caveat. The same deterministic
conditional rule is an equal-budget comparator. N/W/F remain controls.
Related apnea and Friedman target pairs receive collapsed-family sensitivities.
Tables S10–S13 retain this separate cohort. Predictions and source materials
are frozen before requests; target final scoring follows all choices.

### 4.4 EEG generation with a competent no-material control

A fixed Sub09/Sub10 cohort uses distributed preprocessed THINGS-EEG2 arrays.
Each direction predicts a target subject from source observations at 4/12/80
repetitions. All arms share 384 training stimuli, 128 validation stimuli,
24 public calibration stimuli, and 24 final queries (indices 72:96). Final
target arrays are absent from generated-program inputs; query truth is the
observed 80-repeat mean. Normalized RMSE uses target training-mean scalar SD,
then averages equally across the three repeat regimes.

One initial no-material request per direction branches into five revisions
with identical code and public feedback. N adds no report. B retains source
success/failure and its 11-repeat rule; I adds estimator conventions; D adds
boundary drift and precision-matched calibration guidance; ID adds both.
The source method is optional. Twelve requests use identical streaming,
32,768-token ceilings, 480-second timeouts, and one attempt. One initial program
is valid; the other exceeds the fixed stream-record bound and supplies an empty
revision state. These state types remain separate. References and payloads
precede calls; final scoring follows every generation stage (Tables S14-S15).

### 4.5 Sensor feature generation under native and rotated coordinates

UCI HAR's official training participants form disjoint 10/4/7-person
train/validation/query groups: 558/251/460 windows sampled every sixth
participant-class record. Each window has 128 time samples and nine channels.
Training stays native; validation/query are either native or receive one
independent proper rotation per window, shared by the three xyz groups and
constant through time. A frozen Gram-minus-axis rotated-query F1 admission
threshold of 0.05 selects this development task; it is not an unscreened sample.

Two models, two regimes and two draws give eight initial programs, each
branched into N/B/M/C with identical code and public feedback: none, generic
signal background, physical-relation method information, and exact M plus
applicability/check/fallback guidance. Free `build_features` programs return
at most 256 features. All use the same 160-tree ExtraTrees classifier, training
and validation; worker inputs contain no query labels. Forty one-attempt
normal-mode streaming calls use a 32,768-token ceiling. Query scoring follows
all generations. Tables S16-S17 retain every draw, failure and cost.

After development scoring, a separate protocol freezes all 40 request slots
before extracting the official test's 2947 windows from nine unused participants.
Thirty executable programs retain the same training, classifier and features;
each must exactly reproduce its saved development-query predictions. Test
rotations use a new frozen seed. All predictions precede test scoring; failed
original slots remain unavailable. This verifies fixed-program participant
transfer, not new generation or independent-task replication (Tables S18-S19).

### 4.6 Independent-dataset material components

MotionSense's 24 participants split 12/4/8 into train/validation/query,
with 1382/449/921 nonoverlapping 128-sample windows from all 360 trial files.
The nine-channel interface uses userAcceleration, rotationRate and
userAcceleration+gravity. No performance admission selects this dataset.
A short-file extraction stop precedes fits/calls; a frozen length-based trim
amendment retains every file. Sampling, rotations and shared classifier are
specified in Section S5.6.

Six DeepSeek initial programs (two regimes, three draws) branch into N/B/V/R/M/C/P:
none, exact previous background, magnitude information, temporal/cross-vector
relations, exact previous M, exact previous C, and M plus background. C/P
extensions each contain 98 words (710/761 characters). This approximate
length control compares content packages, not a literal component factorial
or tokenizer-matched intervention. All 48 calls share the preceding normal
streaming contract; query scoring follows all generation.

### 4.7 Execution and inference

Protocols, schedules, payloads, reference checks, and candidate hashes are
frozen before each cohort. No content-based retries or response repairs are
used. The scalar studies use DeepSeek and GLM-Flash service aliases at
temperature 0.6, with 4096 completion tokens and up to two transport attempts.
The sufficiency, repair and representation studies use GLM-Flash with an 8192-token
ceiling and one attempt. Repair and fixed-choice representation calls request JSON and
disabled thinking; their observed reasoning-token usage is zero, without a
guarantee about backend semantics. EEG and sensor calls use normal mode and
report reasoning-token usage separately (Sections S5.2 and S5.4).

Revision uses its prospective single-complete-fence extraction, falling back
to strict extraction; strict results remain a sensitivity endpoint.
Sufficiency uses strict bare-code/single-fence extraction. Planned calls stay
in denominators, including length termination. Models have no API seed or
immutable backend version. Draws describe repeated service outcomes.

The sequence is exploratory and reuses families and selected programs.
Cohort-level freezing does not make the whole sequence confirmatory.
We report finite counts and descriptive contrasts without pooled efficacy,
population confidence intervals, or treating records, draws, and forest seeds
as independent task replications. Earlier screens and stopped cohorts remain
in the supplement.

## 5. Results

### 5.1 Task facts and calculation definitions have distinct value

**Table 1. Mapping and definition factorial.** Correct/invalid outputs out of
12 identities per model; every other output remains in the denominator.

| Material | DeepSeek correct | DeepSeek invalid | GLM correct | GLM invalid |
|---|---:|---:|---:|---:|
| None | 1 | 0 | 2 | 8 |
| Mapping only | 6 | 1 | 10 | 2 |
| Definitions only | 7 | 1 | 4 | 5 |
| Both | 12 | 0 | 12 | 0 |

The combined blocks pass every identity; definitions add value when mapping is
present. Convention names can cue formulas and lengths differ, so these are
text interventions, not pure cognitive variables. Definition-only and
no-material success can reflect separate guesses of the unavailable codebook.
Earlier information-deficit controls remain separate (Section S5.3).

**Table 2. Task-sufficiency crossover.** Each row contains 16 GLM outputs.
Other-valid counts are omitted from the columns but retained in N's denominator.

| Task convention | Brief | Target | Opposite | Invalid |
|---|---|---:|---:|---:|
| Missing | None | 7 | 7 | 1 |
| Missing | Correct | 16 | 0 | 0 |
| Missing | Wrong | 0 | 16 | 0 |
| Explicit | None | 16 | 0 | 0 |
| Explicit | Correct | 16 | 0 | 0 |
| Explicit | Wrong | 16 | 0 | 0 |

When a fact is omitted, correct material supplies it and erroneous material
systematically selects the opposite convention. When the fact is explicit,
the current task prevails in this finite cohort. The no-brief complete task is
already at ceiling, and all arms share a priority rule. The result establishes
a local supplementation contrast and local conflict resistance; it cannot
show that redundant priors are generally useless or harmless.

### 5.2 Truthful checks can support the competing target

A reference audit finds that the later component and target-study conflict
records contain 72 public cases across 36 records, all distinguishing the
references. The reports' numerical observations are truthful. Their
interference therefore occurs despite visible information that could identify
the current target.

**Table 3. Revision destinations.** Entries are current/competing/invalid,
each out of 24 outputs on twelve identities. No-report retains the sufficient
current record and other working context.

| Model | Initial candidate | No-report | Report | Report + acceptance |
|---|---|---|---|---|
| DeepSeek | Inverse | 22/2/0 | 18/6/0 | 20/4/0 |
| DeepSeek | Mixed | 23/0/1 | 24/0/0 | 23/1/0 |
| GLM | Inverse | 24/0/0 | 0/21/3 | 18/3/3 |
| GLM | Mixed | 15/0/9 | 1/4/19 | 15/0/9 |

GLM's four competing outputs from mixed candidates differ from the initial
program, demonstrating wrong-reference revision beyond retention. No mixed
output retains the original numerical behavior across 144 calls.

Acceptance improves GLM current outputs over report review by 18 (inverse) and
14 (mixed). Separate-call accounting gives numerical/invalid-to-current
differences of 15/3 and 3/11, respectively: much of the mixed gain is delivery
recovery, not identified causal mediation. Against sufficient no-report,
acceptance is six outputs worse for inverse candidates and tied for mixed;
DeepSeek shows no consistent advantage. Reduced interference does not establish
report usefulness.

There are 43 length terminations and 56 primary/strict classification changes.
Strict GLM current counts are 11/0/8 (inverse) and 10/0/8 (mixed) for
no-report/report/acceptance. The prospective primary extraction and full
repeatability audit remain in Section S2; integration sensitivity qualifies
the numerical contrasts.

### 5.3 Correct API realization does not establish endpoint utility

Of 24 scientific repair replies, 20 satisfy the patch contract and 18 produce
valid predictors. Six failures include diagnostics copied instead of edits,
exact-string mismatches, a missing name, and nonuniform feature rows.
No quality is imputed to failed deliveries.

**Table 4. Audited recipe comparisons.** Final MAE is lower-better.
Values compare R with N on draw 0 of each selected state, using the same split
and forest seed. They are generated-program comparisons.

| State | N MAE | R MAE | Relative change | Realization audit |
|---|---:|---:|---:|---|
| Composition fallback | 0.167590 | 0.103548 | −38.21% | Constructor fixed; 33 structural columns preserved |
| Neighbor fallback | 0.088721 | 0.090039 | +1.49% | Three descriptors restored; first 149 columns preserved |

For composition, R removes the broken constructor and 2,268 caught errors while
preserving structural columns. This is one complete matched comparison: N's
other draw is unavailable and R's other draw also changes structural features.

For neighbors, both R draws and one DR draw restore the three descriptors while
preserving all other columns across 2,268 rows. Complete-helper traces verify
the repair; final MAE is worse. Repeated R draws produce the same predictor,
not independent replications (Section S3).

Other free edits mix feature changes or lack complete delivery, so they do not
identify a general diagnosis-versus-recipe effect. Matrix and endpoint audits
are essential: an exception-free implementation is not a utility measurement.

### 5.4 Comparative utility evidence changes choices, with a simple explanation

Source-validation MAEs favor including composition features
(0.097624 versus 0.140353) and omitting neighbors
(0.087000 versus 0.088388). These historical comparisons, with a one-split
transfer caveat, are the only quality measurements supplied to E and RE.

**Table 5. New-cohort choices and quality.** N: none; R: API recipe;
E: source-validation evidence; RE: both. Choice cells give include frequency
out of four draws. Final MAEs use primary forest seed 42.

| Block | N | R | E | RE | Include MAE | Omit MAE |
|---|---:|---:|---:|---:|---:|---:|
| Composition | 4/4 | 4/4 | 4/4 | 4/4 | 0.111647 | 0.154107 |
| Neighbor | 4/4 | 4/4 | 0/4 | 0/4 | 0.099366 | 0.098406 |

All 32 choices are valid. Composition features are useful, but every arm
already selects them: extra material has zero observed incremental choice
benefit. For neighbors, E and RE omit the block under both option-label orders;
N and R include it. API text alone makes no observed selection difference.
At seed 42, evidence reduces selected MAE by 0.000959, or 0.97% relative to
including neighbors.

![Figure 1. Final MAE difference (omit minus include) on the new composition cohort. Positive values favor inclusion. Panels use different scales. Seed 42 is primary; 73 and 101 are predefined sensitivity checks sharing the same dataset, split, and features. These are endpoint differences between fixed pipelines, not uncertainty intervals or independent task replications.](figures/prior_utility_transfer.svg)

Neighbor omission reduces MAE 0.97%, 1.05%, and 0.73% across the three fixed
seeds. Full-helper tracing confirms valid neighbor features on every new
structure, excluding the original API failure as an explanation. All sixteen
evidence-equipped choices match "pick the smaller source-validation MAE" and
achieve its endpoints. Four draws reuse predictors and three seeds share one
split; this selected-case benefit establishes no LLM selector advantage.

**Historical ordering is not stable across populations.** Two additional
composition-disjoint cohorts give primary neighbor omit-minus-include MAE
+0.001169 and -0.000389; historical omission respectively increases error
1.36% and reduces it 0.45%. Both cohorts change ordering across forest seeds;
eight of nine conditional neighbor intervals across three cohorts span zero.
Current validation selects the worse final alternative in one primary added
cohort. Neither measurement establishes a stable small-effect recommendation.
Table S3 retains every primary comparison. A later two-block development
intervention also finds identical cohort-level choices and MAEs with historical
point estimates and added intervals; Table S4 retains its delivery and request
counts. Saved-score disclosures do not measure experimental cost savings.

### 5.5 Source reports concentrate search more than they improve outcomes

All 864 requests receive responses; 276/288 strict final choices are delivered.
DeepSeek delivers all 144 choices and all 288 proposals. Without reports, its
first proposals are svr (24/48), hist (17/48) or extra (7/48); W and F each
start with hist in 48/48 episodes. Every final choice equals the minimum
available target-validation error, so observed differences arise from the
evaluated candidate sets rather than a superior final selector.

**Table 6. Equal-budget search endpoints.** Each agent row covers twelve
datasets, two splits and two draws (48 delivered choices). Rule rows use the
same baseline and two checks on the 24 target splits. Values are dataset-equal
final normalized MAE; smaller is better.

| Search policy | Source material | Mean normalized MAE |
|---|---|---:|
| DeepSeek N | None | 0.306129 |
| DeepSeek W | Source winners | 0.304970 |
| DeepSeek F | Full source comparisons | 0.302568 |
| Fixed forest, svr | None | 0.300441 |
| Source winner-vote | Source winners | 0.317847 |
| Source full-table mean | Full source comparisons | 0.305189 |

F-N is -0.003561 (five dataset wins, five ties, two losses); F-W is -0.002402
(four wins, five ties, three losses). Collapsing the related insurance pair
gives -0.003885 and -0.002621. Full comparisons therefore have small, mixed
incremental value on this finite corpus. Their advantage over W follows
second proposals after the identical first choice, but separate calls have
no shared randomness and do not identify causal mediation. The fixed no-report
rule beats F by 0.002127. There is no observed overall LLM search advantage
over that prespecified equal-budget comparator.

A retrospective endpoint decomposition separates the gap from untested
candidates from the gap due to selection among tested candidates. For F these
are 0.010225 and 0.001370; for fixed forest/svr, 0.006369 and 0.003099.
The fixed rule's advantage comes from covering better candidates despite a
larger validation-selection gap. Final minima use unavailable test information
and are diagnostic bounds, not usable selection policies (Table S8).

GLM delivers 44/48, 42/48 and 46/48 final choices for N/W/F. Requiring all four
split/draw pairs to deliver leaves only 4/12 datasets for W-N and 6/12 each
for F-N and F-W, with different subsets. These incomplete contrasts cannot
support a full-corpus quality claim; Tables S6–S7 retain proposal failures and
coverage. Searching all five methods also gives a worse mean final error
(0.302847) than the fixed two-check rule, illustrating validation selection
error; it has a larger budget and is not an equal-budget baseline.

### 5.6 Conditional coverage exposes source ties and uneven agent use

The source-only coverage follow-up produces a qualified positive rule result
but little incremental agent value. DeepSeek N/W/F/C means are
0.349235/0.366158/0.358274/0.348343, with all 128 decisions delivered.
C-N has two dataset wins, two ties and four losses. The conditional rule's
0.334999 beats fixed forest/SVR at 0.345639 (five wins, two ties, one loss),
but its entire advantage over DeepSeek C arises on one Friedman target;
the other seven task means tie. Compact C proposals match the prescribed pair
in only 10/24 DeepSeek episodes, without changing the legal budget.
Critically, three portfolios tie on compact source evidence yet give target
means 0.334999, 0.365845 and 0.348343 under the same wide rule. Thus neither
a source optimum nor the selected rule's benefit identifies a robust
recommendation. This prospective cohort completes 256 episodes/768 calls with
246 strict final deliveries; GLM contrasts retain their incomplete subsets
(Tables S10–S13). It shows both a candidate-coverage and a tie-identification
boundary, not a validated briefing policy.

### 5.7 Source fidelity does not add value when the control already calibrates

All twelve EEG requests terminate; eight programs execute. N, B, and D execute
both revisions; neither I program executes, and one ID program executes.
B-N increases
aggregate normalized RMSE by 0.005616/0.001072, or 2.00%/0.39%, in the two
directions. The sole complete ID-N contrast increases it by 0.003186 (1.17%)
and loses in every repeat regime. D-B is near-zero/slightly worse. I-B and
the factorial interaction remain unidentified, not zero (Table S15).

The N programs independently use public calibration and multiple predictors.
The delivered ID program faithfully implements the standardized source
estimator and matched blend, yet loses to N. Source correctness and
reconstruction therefore do not establish incremental value when the agent
already exploits the available evidence. This is a program-level comparison:
multiple code changes, unmatched content length, and one draw per direction
preclude identifying portfolio restriction or an internal anchoring mechanism.

Prospectively fixed source-map blending modestly improves numerical reference
rules, but N still has lower error in both directions. Generated programs have
different model families and unverified fit counts, so this is not an
equal-compute LLM advantage. Neither the reference improvement nor its
calibration mechanism can be reassigned to textual-prior benefit. The two
directions share subjects/stimuli, and conditional stimulus intervals omit
calibration, subject, and generation uncertainty.

### 5.8 Physical-relation material can improve an already invariant-aware control

All 40 sensor requests terminate; 30 programs execute (DeepSeek 19/20,
GLM 11/20). Nine replies end at length; one complete GLM program has a
broadcast error. DeepSeek native N/B/M/C mean F1 is
0.877687/0.874511/0.929340/0.887327. Both M-N pairs improve; M-B is +0.054830.

**Table 7. Sensor development and official-test contrasts.** Each numerical
cell gives development / test macro F1 difference, favoring the left arm.
Complete/planned draws are unchanged. Regimes share recordings; test uses
unused participants and the same saved programs, not independent tasks.

| Model | Regime | M-N dev / test | Complete | C-M dev / test | Complete |
|---|---|---:|---:|---:|---:|
| DeepSeek | Native | +0.051653 / +0.029427 | 2/2 | -0.042013 / -0.040004 | 2/2 |
| DeepSeek | Rotated | +0.033809 / +0.046354 | 1/2 | -0.034849 / -0.011431 | 2/2 |
| GLM | Native | +0.033118 / +0.053359 | 1/2 | -0.033420 / -0.011248 | 1/2 |
| GLM | Rotated | +0.000548 / +0.013042 | 1/2 | -0.004295 / -0.019150 | 1/2 |

N already computes magnitudes, inner products or gravity projections. M
adds/reorganizes temporal vector angles, difference norms and cross-vector
relations; native programs also retain directional features. This is not first
acquisition of invariance. Multiple changes prevent causal feature attribution.
All four complete DeepSeek C-M pairs and both GLM pairs lose. C bundles
applicability, checking, fallback and length, so the loss does not identify
condition-text harm or attention. GLM's available M-B contrasts are only
+0.000013/+0.000548. Method knowledge has local incremental value, while
neither reliable cross-model benefit nor an improved conditional format is established.

All 30 programs pass exact development-prediction identity and execute on
the official test; an independent audit reconstructs 76 agent/reference
prediction sets. Every complete test M-N pair improves and C-M pair loses.
Both native DeepSeek M-N draws improve eight of nine participants and lose
one. However, rotated draw 1 M-B reverses to -0.001486, and native DeepSeek
C-N reverses from mean +0.009640 to -0.010577. GLM M-B becomes positive
but remains one pair per regime. Holdout verification strengthens these local
contrasts while preserving program-level and population variation.

### 5.9 Replication narrows the content explanation

MotionSense delivers 45/48 executable programs; all responses end normally.
Three code errors leave native V draw 0 and rotated M/C draw 1 unavailable.
Table 8 retains contrast-specific coverage rather than comparing unmatched means.

**Table 8. New-program MotionSense comparisons.** Absolute query macro F1
differences with complete/planned draw counts. M and C are unchanged UCI texts;
P extends M with general background of similar length.

| Contrast | Native F1 difference (complete) | Rotated F1 difference (complete) |
|---|---:|---:|
| M-N | +0.011679 (3/3) | +0.009561 (2/3) |
| M-B | +0.011861 (3/3) | +0.016201 (2/3) |
| C-M | -0.007299 (3/3) | -0.013205 (2/3) |
| C-P | -0.009158 (3/3) | -0.003209 (2/3) |

Native M-N draws are +0.034573/-0.009397/+0.009863; rotated complete draws
+0.016840/+0.002282. All five M-B pairs improve, while all five C-M pairs lose.
The benefit therefore replicates in average within-domain contrasts, not
every generation. Component contrasts do not isolate an effective knowledge
unit: native M-R is -0.001120 (3/3), rotated +0.005505 (2/3); M-V is near
zero (+0.000535/+0.001800, each 2/3). The full package is not uniformly better.

Native C loses to P in all three draws; rotated C-P splits one loss/one win.
P-M is +0.001860 natively but -0.009996 rotated. General elaboration can also
hurt, and roughly matching length does not remove content/program differences.
Neither condition-text harm nor length alone explains every observed contrast.
The audit reconstructs all 48 streams and 106 prediction sets without calls
or refits (Tables S20-S23). One model, one added dataset and shared training
limit broader efficacy, content attribution and cost claims.

Post hoc rotation-column masking further rejects a simple invariance-count
account (Tables S24-S25). In HAR native draw 1, M has 101/244 empirically
invariant columns versus N's 117/247, yet improves full-program F1 by
0.023219. All five executable rotated MotionSense N/M programs are entirely
invariant on the finite probes; keeping invariant columns reproduces full
predictions, including the unequal N/M quality. Every native M program loses
quality when sensitive columns are removed. These masks preserve feature
dimensions but refit the classifier: they diagnose numerical representations,
not textual mediation or global invariance.

A subsequent matched-state fact/construction factorial is technically
inconclusive. After five consecutive DeepSeek service failures, its recorded
stop retains 41/80 started requests, 39 terminal records, two interrupted
unknown outcomes and 39 unrun slots. Eighteen programs execute, but no
four-arm block is complete. The only O-G pairs are +0.029362 on native
HAR/GLM, -0.005580 on native MotionSense/DeepSeek and +0.016923 rotated.
These sparse reused-query comparisons do not rank facts against constructions
or identify their interaction (Tables S26-S29).

## 6. Implications for Evidence-Guided Briefing

Target-agreement gains resolve omitted task facts. Method
guidance and historical comparisons have less reliable incremental value:
realization can hurt, historical rankings can reverse, and a no-material agent
can already use the recommended calibration. The evidence thus supports a
decision-specific evaluation, not a ranking of document formats.
The sensor result adds a useful positive case: concrete physical relationships
can improve a competent control's representation. More applicability guidance
does not reliably preserve that gain; content adoption and utility need measurement.
The independently collected replication supports a local method-package benefit,
while component and elaboration controls block stronger single-content explanations.

For EGAB, a proposed brief should name the unresolved choice and the evidence
that distinguishes its alternatives. Target conventions, implementation
recipes, and comparative measurements justify different decisions. Evaluate
them against a sufficient no-material control and, where possible, a simple
same-information policy under the same target-feedback budget. Method adoption
and endpoint improvement require separate measurements.

Source reports should retain measurement conditions, alternatives, and
transfer uncertainty. The source-tied portfolios show why a single winner
can conceal unresolved recommendations. Public calibration provides evidence,
but not an oracle: it sometimes selects the worse final alternative. Added
intervals alone do not improve the observed representation choices (Table S4).
Verification, source fidelity, and uncertainty disclosure therefore do not
constitute a validated briefing policy.

These findings identify failure boundaries and motivate testing the
material-by-decision hypothesis on independent tasks. They do not validate
an automatic selector, structured-card advantage, or net-cost savings.

## 7. Limitations

Tasks are deliberately selected, not representative samples. Scalar operations
are authored, and missing-task surfaces omit a necessary fact. Scientific
feature programs were selected after failures on one property dataset.
Composition-disjoint cohorts do not establish prototype, external-domain, or
all-history separation. The two regression corpora contain related task pairs,
native numeric encodings, and possible source/target domain overlap. Temporal
data use random-group splits, not future-forecasting evaluation. The five-method
registry measures search choices, not unrestricted coding or actual sequential
fitting cost. Feature count is an authored source stratification; the
coverage rule's gap over its agent counterpart occurs on one synthetic task.

Content, wording, and usually length vary together. Convention names cue
formulas; task-priority instructions qualify conflict resistance. Report
highlighting changes summary and salience, while candidate states change
correction burden. These are exact text contrasts, not internal mechanisms.
Finite probes do not prove all-input correctness. Invalid outputs, extraction
sensitivity, mutable service aliases, few unseeded draws, and unavailable
immutable backend versions limit replication. Different delivery contracts
across cohorts do not identify causal interface benefits.

The EEG contrast uses one shared subject pair, one valid and one empty initial
state, and incomplete factorial delivery. Upstream EEG preprocessing uses both
partitions, shared stimulus images recur, and full archive SHA/CRC are
unverified; this is not fully inductive raw-data evaluation. Its static program
gate is not OS isolation. The negative delivered contrasts are local
counterexamples, not a general law of prior harm or an estimated I effect.

The sensor family was admitted using reference performance before agent calls.
Native and rotated conditions share recordings; authored rotations are not
natural deployment shift. Its two draws share training and no backend seed.
Missing GLM outputs, bundled program/content changes and overlapping windows
limit efficacy and mechanism claims. Participant diagnostics are not independent
task replications. The official test verifies the same frozen programs on one
dataset after observing development scores, not agent generation or task
replication. UCI's upstream filtering/overlapping windows are retained;
archive CRC and SHA verification do not remove preprocessing limitations.
MotionSense replicates generation within the same domain on one additional
dataset with a single model. Its pre-fit extraction amendment, three code
failures, finite draws and approximate length matching are retained. V/R are
text packages rather than a factorial feature intervention. Independent
acquisition does not yield a representative task sample or causal mediation.
The column diagnostic uses finite training probes and includes constant
columns; classifier refits change splits and cannot decompose text effects.

Forest seeds are within-split sensitivity checks; masks alter available split
candidates. Feature programs can inspect unlabeled query structures, without
strictly inductive preprocessing. Bootstrap intervals condition on fixed
predictors, exclude training variability, and are not multiplicity-adjusted
population tests. Representation choices match a simple rule, historical
neighbor orderings are unstable, and full-report search loses to its fixed
equal-budget control. GLM's missing decisions further limit quality claims.
Autonomous EGAB benefit and a general material-selection policy remain untested.

## 8. Conclusion

Prior value is incremental to the agent's existing information and actions.
Explicit conventions resolve omitted targets; truthful competing checks can
disrupt sufficient records. Verified API repair need not help prediction,
historical rankings need not transfer, and source-optimal policies can remain
unidentified for target tasks. In EEG generation, even faithful source
implementation with calibration loses to controls that already calibrate.
Physical-relation material improves sensor features locally, but its augmented
condition module loses against method alone and GLM gains are inconsistent.
Independent-dataset generation repeats smaller mean method gains and extension
losses, while component and elaboration contrasts resist a single-content account.
Finite column masks also show that invariance counts alone do not explain gains.
These results support separating target agreement, realization, delivery, and
endpoint utility. They establish failure boundaries and local benefits, while
leaving effective prior selection and general agent gains open.

### Artifacts

Frozen protocols, raw replies, matrices, predictions, and audits are retained
in the repository. The supplement indexes earlier and stopped studies.
The reproduction guide specifies zero-call table/figure reconstruction and
rendering. The evidence manifest maps every main table to saved selectors and
source hashes; it does not pool cohorts or rescore candidates.

## References

1. Lewis et al. (2020). *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*. https://arxiv.org/abs/2005.11401
2. Yao et al. (2023). *ReAct: Synergizing Reasoning and Acting in Language Models*. https://arxiv.org/abs/2210.03629
3. Shinn et al. (2023). *Reflexion: Language Agents with Verbal Reinforcement Learning*. https://arxiv.org/abs/2303.11366
4. Zhao et al. (2023). *ExpeL: LLM Agents Are Experiential Learners*. https://arxiv.org/abs/2308.10144
5. Wang et al. (2024). *Agent Workflow Memory*. https://arxiv.org/abs/2409.07429
6. Madaan et al. (2023). *Self-Refine: Iterative Refinement with Self-Feedback*. https://arxiv.org/abs/2303.17651
7. Gou et al. (2023). *CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing*. https://arxiv.org/abs/2305.11738
8. Huang et al. (2023). *Large Language Models Cannot Self-Correct Reasoning Yet*. https://arxiv.org/abs/2310.01798
9. Gao et al. (2023). *RARR: Researching and Revising What Language Models Say, Using Language Models*. https://arxiv.org/abs/2210.08726
10. Packer et al. (2023). *MemGPT: Towards LLMs as Operating Systems*. https://arxiv.org/abs/2310.08560
11. Liu et al. (2023). *Lost in the Middle: How Language Models Use Long Contexts*. https://arxiv.org/abs/2307.03172
12. Dunn et al. (2020). *Benchmarking Materials Property Prediction Methods: The Matbench Test Set and Automatminer Reference Algorithm*. https://doi.org/10.1038/s41524-020-00406-3
13. Lai et al. (2022). *DS-1000: A Natural and Reliable Benchmark for Data Science Code Generation*. https://arxiv.org/abs/2211.11501
14. Kim et al. (2026). *Memory Transfer Learning: How Memories are Transferred Across Domains in Coding Agents*. https://arxiv.org/html/2604.14004
15. Gloaguen et al. (2026). *Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?* https://arxiv.org/html/2602.11988v3
16. Epistasis Lab (2025). *PMLB: A Curated Supervised-Learning Dataset Repository*. https://github.com/EpistasisLab/pmlb/tree/7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68
17. Feurer et al. (2022). *Auto-Sklearn 2.0: Hands-free AutoML via Meta-Learning*. Journal of Machine Learning Research, 23(261):1–61. https://jmlr.org/papers/v23/21-0992.html
18. Anguita et al. (2013). *Human Activity Recognition Using Smartphones*. UCI Machine Learning Repository. https://doi.org/10.24432/C54S4K
19. Yurtman and Barshan (2017). *Activity Recognition Invariant to Sensor Orientation with Wearable Motion Sensors*. Sensors, 17(8):1838. https://doi.org/10.3390/s17081838
20. Malekzadeh et al. *MotionSense Dataset*. Author repository, commit 261cb0d60611a049ab38127738e42cc510ed50f4. https://github.com/mmalekzadeh/motion-sense/tree/261cb0d60611a049ab38127738e42cc510ed50f4
21. Guo et al. (2024). *DS-Agent: Automated Data Science by Empowering Large Language Models with Case-Based Reasoning*. https://arxiv.org/html/2402.17453v5
