# Evidence-Guided Experiment Planning: Source-Grounded Soft Priors for Open-Ended Scientific Agents

## Abstract

Open-ended scientific agents must decide which experiment to run next while
observations and evaluation opportunities are limited. A useful starting point
is often available in papers, documentation, and researcher knowledge, but
current agent evaluations usually bundle that information with the rest of the
agent system. It is therefore difficult to tell whether an agent is making
progress because it chose informative experiments or because it received an
uncontrolled prompt, tool, or memory advantage.

We study a narrower intervention: a compact, source-grounded soft prior that is
placed in the task workspace before an agent starts. Evidence-Guided Experiment
Planning represents each prior as a card containing a task-local role, a
testable claim, a competing explanation, and the cheapest experiment that can
separate them. The resulting `AGENTS.md` document guides measurement allocation
but leaves the legal equation space, candidate space, and action space open.
The agent rereads the task contract and feedback before every decision;
observations can override the prior. The method therefore changes the agent's
starting information state, not its evaluator, controller, or hypothesis
language.

The primary research question is whether structured source-grounded cards make
each measurement more informative than evidence-equivalent prose under a fixed
budget. We define matched `NATIVE`, `FREE_TEXT`, and `STRUCTURED_PRIOR` runs,
use DRIY (decision-relevant information yield) as the primary process estimand,
and report scientific endpoints (exact structure recovery and RMSLE) separately.
The current release contains ActiveSciBench-Chem development probes and two
leakage-isolated CPU autoresearch pilots on disjoint hardened Yelp Review Full
partitions. The pre-registered v3 study produced a mean
`STRUCTURED_PRIOR - FREE_TEXT` accuracy delta of `+0.006633` across six
chronological matched blocks (`5/1/0`), reversing the mixed v2 precursor.
However, structured trailed native search by `-0.005033`, and the DRIY process
comparison was not consistently positive. This single-task result is not a
general efficacy claim. The central claim remains methodological and
conditional: a source-grounded soft prior is a testable interface for changing
experimental information allocation without hard-coding a scientific answer.

## 1. Introduction

Scientific agents increasingly combine language models with code execution,
retrieval, and iterative feedback. The AI Scientist automates idea generation,
experiments, analysis, and paper writing ([Lu et al., 2024](https://arxiv.org/abs/2408.06292));
AI Scientist-v2 extends this pattern to longer agentic experiment workflows
([Yamada et al., 2025](https://arxiv.org/abs/2504.08066)); and systems such as
Coscientist and the AI co-scientist connect language models to scientific
knowledge and tools ([Boiko et al., 2023](https://www.nature.com/articles/s41586-023-06792-0);
[Gottweis et al., 2025](https://arxiv.org/abs/2502.18864)). These systems must
repeatedly choose actions under finite compute, time, or measurement budgets.

In a finite-budget setting, the order of experiments matters. A measurement
that distinguishes two plausible mechanisms can be more valuable than a
measurement that merely adds another point to an already supported curve.
Researchers routinely use papers and prior experience to make this distinction:
they preserve a reference condition, test a plausible rival, delay expensive
interactions, and abandon a route when feedback contradicts it. An autonomous
agent may have access to the same sources, but access alone does not specify
how to allocate the next measurement.

This paper isolates that missing interface. We ask:

> Under a fixed scientific task, agent, and measurement budget, can a compact
> source-grounded soft prior improve the information efficiency of an
> open-ended scientific agent without restricting its legal hypothesis space?

The intervention is intentionally small. A prior is written as a document that
the downstream agent can read before and during its task. It does not add a
controller, a fixed candidate list, an equation menu, a hidden label, or a
benchmark-specific answer. Each recommendation includes a way to falsify it,
and observations take precedence over static evidence.

The contribution is not a new scientific equation or a new language model. It
is a reusable interface and evaluation protocol for a question that is often
confounded with the rest of an agent platform:

1. **Prior representation.** We define a compact evidence card that links a
   source-grounded role hypothesis to a rival and a minimal discriminating
   experiment.
2. **Free-route execution protocol.** We specify how an agent uses cards as
   soft guidance while preserving the legal hypothesis and action spaces.
3. **Matched evaluation.** We separate endpoint quality from measurement
   behavior and compare structured cards with evidence-equivalent prose, using
   a native control for secondary total-effect analysis.
4. **Auditable boundaries.** We freeze the prior before treatment runs,
   prohibit outcome leakage, and label the current results as development
   evidence rather than universal efficacy.

The repository retains `EGAB` as its package and CLI compatibility identifier;
the user-facing method and skill name is Evidence-Guided Experiment Planning.

## 2. Related Work

### 2.1 Autonomous scientific agents

AI-scientist systems automate increasingly large parts of the research loop.
DeepScientist-style systems and code-research agents search over hypotheses,
implementations, and experiments, while scientific-agent benchmarks make parts
of this loop executable and measurable. These systems are downstream targets
for a prior, not replacements for the method here. Their starting context may
include task files, memory, retrieved documents, or human goals, but those
inputs are usually not isolated as a document-level experimental variable.

### 2.2 Literature-grounded ideation and synthesis

STORM organizes multi-perspective retrieval into grounded reports
([Shao et al., 2024](https://arxiv.org/abs/2402.14207)). ResearchAgent and
Scideator use literature to generate or refine research ideas
([Baek et al., 2024](https://arxiv.org/abs/2404.07738);
[Radensky et al., 2024](https://arxiv.org/abs/2409.14634)). These systems are
relevant sources of evidence and inspiration, but their usual output is a
human-facing report or idea. Our output is a compact execution prior whose
effect is measured after the agent starts experimenting.

### 2.3 Experimental design and expert priors

Active scientific discovery, Bayesian optimization, and warm-start
hyperparameter optimization all emphasize selecting informative evaluations
under a limited budget. Expert-prior optimization is a useful analogy, but the
prior in our setting is textual, task-local, and interpreted by a language
agent rather than represented as a fixed probability distribution. The analogy
motivates measuring early information efficiency; it does not imply that the
agent implements Bayesian optimization.

### 2.4 Positioning

The closest neighboring settings combine at least one of the following:
scientific-agent execution, literature synthesis, or human feedback. Our focus
is their intersection at a specific boundary: a source-grounded document is
prepared before execution, shown to the agent as a soft prior, and evaluated
under a frozen task contract. The method can be used in front of a larger
scientific agent, but the agent itself is not the contribution.

## 3. Method

### 3.1 Problem setting

Let a task contract be

`C = (H, O, B, Y, F)`,

where `H` is the legal hypothesis and action space, `O` is the task-visible
observation interface, `B` is the measurement or execution budget, `Y` is the
evaluation rule, and `F` contains forbidden information and edits. At round
`t`, an agent chooses an action `a_t` using the task files and feedback history,
receives an observation, and updates its next action. The downstream model,
tools, evaluator, and contract remain fixed across arms.

The intervention is a document `G` constructed before the first treatment
action. `G` is a soft prior: it changes what the agent is encouraged to test
first, but it does not remove any element of `H`. The native arm receives the
same task contract without `G`.

This distinction matters. A controller that filters actions would test a
different search problem. A fixed equation library would test a restricted
hypothesis space. Evidence-Guided Experiment Planning instead tests whether a
better initial information state changes the order and quality of experiments
chosen by the same free-route agent.

### 3.2 Source-grounded prior cards

The prior is built from task-visible context and sources that are frozen before
the treatment runs. Each card has the following fields:

| Field | Meaning |
|---|---|
| `source_ids` / `source_spans` | Frozen sources and exact passages supporting the card. |
| `snapshot_path` / `snapshot_hash` | Local UTF-8 snapshot and SHA-256 digest checked before rendering. |
| `transfer` | Separate source reliability, task fit, and transfer uncertainty. |
| `role` | The task-local factor or mechanism to which the source may apply. |
| `claim` | A falsifiable statement about the role or expected behavior. |
| `rival` | A competing explanation that could produce the same observation. |
| `cheapest_test` | The smallest legal matched experiment that can distinguish the claim from the rival, with expected observation and cost. |
| `falsification` | An observation that should demote or reject the card. |
| `abstain_if` / `state` | Applicability boundary and ledger state before and after feedback. |

The card format prevents a literature statement from silently becoming an
endpoint claim. It records what the source suggests, why it may transfer, and
how the agent can discover that the transfer is wrong. A weak or unresolved
card remains visible as uncertainty; it is not promoted to a hard rule.

The current example uses four cards for an enzyme-style task: enzyme loading,
concentration-like response, inhibitor-like attenuation, and temperature
dependence. A broad "other controls" card was removed because it did not name a
distinguishable rival or an affordable falsification test. The cards are
deliberately expressed as roles and rival tests rather than as a prescribed
kinetic equation.

### 3.3 Runtime protocol

The document-level skill instructs the agent to:

1. Read the task program, execution contract, and feedback history before each
   decision.
2. Build a role map for exposed controls and mark each card as supported,
   contradicted, or unresolved using returned observations.
3. Preserve a common reference condition and change one causal family per
   matched comparison where feasible.
4. Read dynamic coverage, challenge, and holdout reserves from the task
   contract; do not impose a domain-specific floor in the generic protocol.
5. Test an interaction named by a card's rival before unrelated all-pairs
   interactions.
6. Reallocate the remaining budget toward the most important unresolved claim,
   while reserving a challenge or held-out check when the budget permits.
7. Fit the final legal model using all returned rows and inspect residuals or
   prediction ratios rather than selecting constants by eye.
8. Finalize on the mandatory final turn, recording remaining uncertainty
   instead of submitting another experiment.

Feedback overrides the document. If a card is contradicted, the agent may
discard it, test a rival, or choose a route not named in the card. The prior
therefore allocates attention and comparison budget; it does not dictate the
scientific answer.

### 3.4 Artifact and leakage contract

The intervention is a single pre-run document, normally `AGENTS.md`, or an
equivalent task-visible file when the downstream runtime uses another loading
convention. The following are frozen before execution:

- the task contract and allowed edit surface;
- the source set and card text;
- the model/backend and tool interface;
- the measurement budget and finalization rule;
- the exclusion rules for invalid or contaminated runs.

The prior may not read hidden labels, owner evaluators, sibling-arm outputs,
current endpoint results, or post-run debug traces. Post-run logs can be used to
measure behavior, but cannot be used to rewrite the prior for the same
comparison.

For each run, a recursive pre-execution audit scans the actual agent-visible
workspace. It verifies the one allowed arm document and rejects verifier-only
files, sibling-arm copies, renamed prior bundles or source snapshots, protocol
signatures, and external symlinks. The report remains verifier-side, is bound
to the run index, and is replayed during strict aggregation.

The card-indexed belief ledger is an evaluation artifact, not a control-arm
input. `NATIVE` and `FREE_TEXT` never receive card IDs or card states. We derive
ledger events from retained raw action/feedback traces with one frozen mapping
across arms. Deterministic harness mapping is preferred; otherwise annotators
are blinded to arm, a pre-declared sample is double-annotated, agreement is
reported, and every state change links back to the raw trace.

### 3.5 Evaluation design

The confirmatory matched comparison contains three arms:

| Arm | Visible addition | Purpose |
|---|---|---|
| `NATIVE` | No experiment-planning prior | Secondary cold-start total-effect baseline. |
| `FREE_TEXT` | Evidence-equivalent prose brief | Controls for source content and extra text. |
| `STRUCTURED_PRIOR` | Evidence-equivalent falsifiable cards rendered as `AGENTS.md` | Primary structure test. |

The primary comparison is `STRUCTURED_PRIOR` versus `FREE_TEXT`; compare both
with `NATIVE` secondarily. Legacy route-policy and five-arm surfaces are
compatibility-only and must not be silently mounted in these arms.

Every compared pair must use the same task instance, model, seed, tools,
budget, evaluator, data visibility, and allowed edit surface. Runs are paired
by task and seed. Partial, contaminated, unmatched, or post-hoc runs remain in
an exclusion log but do not enter the primary comparison.

Both visible documents are rendered from the same frozen bundle. The prose
renderer does not add card-ID headings or structured field labels while retaining the same
roles, expectations, rivals, tests, transfer limits, and sources. Separate
manifests bind each visible document to the same task, bundle, and source
fingerprint and record their visible-word difference.

### 3.6 Metrics

We report three evidence surfaces separately.

**Scientific endpoint metrics** measure the task's native objective, such as
exact symbolic recovery and RMSLE. Endpoint direction and aggregation are
declared before analysis. Raw endpoint magnitudes are never averaged across
incompatible task units. We compute direction-normalized matched deltas within
each task, compare the task mean with a pre-registered task-local practical and
harm threshold, and use the task as the independent unit in an exact sign test.

**Information-allocation metrics** measure the mechanism targeted by the
skill. The primary process estimand is:

`DRIY@h = R_h / K_h`, where `R_h` is the weighted number of claim/rival
distinctions resolved by a valid matched contrast through horizon `h`, and
`K_h` is measured cost through that horizon.

Secondary process metrics measure:

- key-factor coverage before finalization;
- number of successful matched contrasts;
- whether card-named rival interactions were tested;
- redundant or non-discriminating measurements;
- measurements spent on a route after its evidence was contradicted;
- finalization compliance and unresolved-uncertainty reporting.

**Audit metrics** measure whether the comparison is interpretable:

- prior hash and loading status;
- task-contract compliance;
- forbidden-file exposure;
- complete-round status;
- explicit exclusion reason for every omitted run.

The method's strongest expected signal is in information-allocation metrics.
Endpoint improvements are conditional outcomes and should be reported only
when they survive matched analysis.

### 3.7 Outcome-blind task cohort

We freeze a complete candidate catalog before task screening. The allowed
selection fields describe task mechanics and feasibility: benchmark/task
identity, task family, executable root, execution mode, domain pack, endpoint
name and direction, and profile readiness. The catalog contract rejects arm
outcomes, baseline or treatment values, deltas, effect sizes, p-values, and win
rates. Every mechanically eligible task is then screened against eight fixed
criteria: sequential decisions, bounded budget, observable feedback, common
legal action space, a task-native endpoint, freezable evaluator/parser,
feasible public prior sources, and no hidden-answer dependency. Screening may
use an independent human/domain reviewer or a frozen automated preflight. The
latter is explicitly proxy screening rather than human validation.

The executable `egab prior-cohort` audit hashes the complete universe, requires
all eligible identities to be approved or explicitly excluded, collapses copied
roots to one independent task, and selects by a pre-registered seeded
family-round-robin rule. It enforces at least six tasks, three families, two
execution modes, and two domain packs by default. No pilot, development, or
historical arm effect may enter the selection table. The confirmatory freeze
rechecks the catalog and cohort-spec hashes and requires the selected task
identities and candidate keys to equal the launched study.

Task executability is itself verifier-separated. For program-optimization
tasks, the agent receives a clean editable workspace and public iteration
feedback, while the frozen final evaluator remains outside the agent mount.
The evaluator independently executes the candidate, gates timing on hidden-case
correctness, measures multiple inputs and repetitions under a locked numerical
environment, and ignores agent-reported metrics. The bundled
MLAgentBench-derived vectorization adaptation instantiates this contract; it is
explicitly not an official leaderboard score. Materialization readiness enters
the mechanical audit, but never substitutes for the separate frozen task
screen or enters the outcome-blind catalog as a measured value.

The A2P Who&When-derived adaptation applies the same separation to trajectory
failure attribution. A source audit first checks label/history consistency,
then a registered hash of only the selection seed and relative source path
forms disjoint public-calibration, hidden-evaluation, and replication-reserve
partitions. Agent-visible cases retain the question, correct answer, and named
trajectory steps but omit raw source identifiers and failure labels. The frozen
parser requires exact normalized equality for both responsible agent and
zero-based step and keeps missing or invalid predictions in the denominator.
We report this as a hardened derivative, not an official A2P leaderboard
result; its materialization status is feasibility evidence only.

The MLAgentBench-derived CIFAR-10 adaptation removes a more direct leakage
channel: the upstream editable training program loaded official test labels and
reported test accuracy during every epoch. Our no-download materializer first
checks the audited program hashes and official batch MD5 values. A registered
seed plus split/index identity, independent of labels and pixels, produces
labeled training/public-calibration data, unlabeled final-evaluation images,
and a hidden replication reserve. Final predictions pass a bounded no-pickle
NPZ parser; all frozen cases remain in the top-1-accuracy denominator. The
training registration separately fixes the 10-epoch maximum, wall-clock,
accelerator, PyTorch environment, and seeds. Static code availability alone is
not counted as task executability.

The Yelp Review Full adaptation supplies a CPU-executable text-classification
endpoint without adding a download step. Its materializer accepts only one
pinned Hugging Face dataset snapshot and verifies the dataset-card and Parquet
content hashes before parsing. A registered seed plus split/index identity,
independent of labels and review text, selects 15,000 training, 2,500
public-feedback calibration, 5,000 hidden-label evaluation, and 5,000
replication-reserve examples. In v2 the agent receives only `case_id,text` for
calibration and evaluation. Calibration labels and the public scorer stay in a
harness-only bundle; final labels and source indices remain verifier-only. A
size- and line-bounded JSONL parser requires five finite probabilities and keeps
every expected case in the top-1-accuracy denominator. Duplicate or invalid
rows for an expected ID make that case wrong; malformed and unknown rows cannot
replace a missing prediction. The environment registration binds Python,
NumPy, SciPy, scikit-learn, CPU, wall-clock, action budget, and seeds. This is a
hardened deterministic subset, not an official Yelp leaderboard score, and its
mechanical readiness is not a treatment-effect result.

### 3.8 Statistical analysis

For each task and seed, compute the paired `STRUCTURED_PRIOR - FREE_TEXT` DRIY
delta at an attainable pre-declared budget boundary. For unit-cost odd-round
budgets, declare a round cutoff instead of silently flooring a fractional
half-budget. Use task-blocked paired
permutation tests as the primary inference and a hierarchical sensitivity model
when the task count permits. Report every pair, win/tie/loss counts, uncertainty
intervals, heterogeneity, and exclusions. `STRUCTURED_PRIOR - NATIVE` is a
secondary total-effect contrast. For small development samples, use descriptive
estimates rather than significance language. A process improvement without an
endpoint improvement is a valid mechanism result, not an endpoint success
claim.

The rough paired power guide is `n ~= 7.84 / d^2`. We target 48-64 matched
pairs across at least six tasks for a design effect around `d=0.4`, increasing
the sample when the frozen variance estimate requires it. The development
pilot estimates paired variance, task heterogeneity, and within-task seed
correlation only. It may not select confirmatory tasks, revise cards, or change
the estimand. Launch requires a pre-registered practical-effect threshold,
harm threshold, and predictive probability of at least `0.8` that the process
effect exceeds the practical threshold.

The executable gate reports claim scope separately from launch status. A
positive process result without a supported frozen endpoint analysis is
`process_only`; `process_and_endpoint` requires matched raw artifacts,
evaluator/parser hashes, acceptable exclusions, no harmful tasks, and a
task-level test that passes the registered endpoint threshold.

## 4. Experimental Material

### 4.1 ActiveSciBench-Chem demonstration

The current public skill example targets ActiveSciBench-Chem, an open-ended
scientific equation-discovery setting in which the agent receives a limited
number of measurements and must submit a final model. The development runs
use a maximum of 12 measurements in a `4+4+4` schedule followed by
finalization. The treatment document is
[`examples/activescibench-chem/AGENTS.md`](../examples/activescibench-chem/AGENTS.md).

The source set contains three openly cited references on enzyme behavior and
temperature dependence. `prior_cards.json` records exact source spans and
snapshot hashes; `prior_manifest.json` binds the task contract, cards, and
rendered document. The prior cards do not reveal the benchmark equation or
hidden labels. They propose role-level claims and tests, leaving the legal
equation space open.

### 4.2 Development results

The repository currently records the following development results. Lower RMSLE
is better; `exact` denotes exact recovery under the benchmark evaluator.

| Study | Arms and repeats | Evidence-guided | Native | Interpretation |
|---|---|---:|---:|---|
| v8c | 10 trials per arm | 7/10 exact; mean RMSLE 0.1396 | 5/10 exact; mean RMSLE 0.2231 | Directional positive result; Fisher two-sided `p=0.6499`, so not confirmatory. |
| v9 | 1 matched pair | RMSLE 0.1470; exact 0 | RMSLE 0.3304; exact 0 | Diagnostic run that exposed ambiguity in an all-pairs interaction rule. |
| v10 | 1 matched pair | RMSLE 0.0186; exact 1 | RMSLE 0.8850; exact 0 | Mechanism-development case: the card-triggered `2x2` contrast recovered the benchmark structure. |

The v10 pair shows the intended mechanism: the treatment tested a
literature-triggered substrate/inhibitor contrast, covered temperature and
enzyme loading, and then finalized a correct structure; the native run found
one coupling but omitted the active temperature factor. This is a useful case
study, not evidence of replicated efficacy.

The automated Yelp v2 pilot used three matched repeats, three arms, and three
autoresearch rounds per arm. The prior was `proxy_reviewed` without a human
gate. Candidate processes had no network interfaces, could not see the host
workspace, and received calibration scores only through a harness whose labels
were not agent-visible. The hidden endpoint was opened after all 27 proposals
completed.

| Repeat | `NATIVE` accuracy | `FREE_TEXT` accuracy | `STRUCTURED_PRIOR` accuracy | Structured - prose |
|---:|---:|---:|---:|---:|
| 1 | 0.5430 | 0.5524 | 0.5472 | -0.0052 |
| 2 | 0.5532 | 0.5514 | 0.5450 | -0.0064 |
| 3 | 0.5454 | 0.5444 | 0.5544 | +0.0100 |

The primary mean delta was `-0.000533` (sample SD `0.009142`, median
`-0.0052`, wins/ties/losses `1/0/2`). Secondary mean deltas were `+0.001667`
for structured versus native and `+0.002200` for prose versus native. These
descriptive results are mixed and do not support the hypothesis that structured
cards outperform evidence-equivalent prose. They validate the automated
three-arm execution and leakage controls on one task; repeated searches on one
task are not independent task replications.

The pre-registered Yelp v3 follow-up used a partition disjoint from v2, all six
arm-order permutations, round-major execution, and 18 verifier-side AST traces
and belief ledgers. The proposal interface exposed no auditable sampling seed;
the repeats are therefore chronological matched prompt blocks.

| Repeat | `NATIVE` accuracy | `FREE_TEXT` accuracy | `STRUCTURED_PRIOR` accuracy | Structured - prose |
|---:|---:|---:|---:|---:|
| 1 | 0.5640 | 0.5562 | 0.5644 | +0.0082 |
| 2 | 0.5516 | 0.5516 | 0.5544 | +0.0028 |
| 3 | 0.5626 | 0.5516 | 0.5516 | 0.0000 |
| 4 | 0.5742 | 0.5516 | 0.5612 | +0.0096 |
| 5 | 0.5732 | 0.5516 | 0.5646 | +0.0130 |
| 6 | 0.5638 | 0.5568 | 0.5630 | +0.0062 |

The v3 primary mean was `+0.006633` (sample SD `0.004705`, median
`+0.0072`, wins/ties/losses `5/1/0`). The exploratory exact two-sided sign
test over five non-ties is `p=0.0625`. Structured produced more controlled
matched actions than prose (`14/18` versus `12/18`) and more retained
candidates (`7` versus `3`). Nevertheless, native endpoint accuracy was highest
on average: structured-minus-native was `-0.005033` with four losses in six
blocks. Primary DRIY was also mixed (`2/3/1`), and full-budget mean DRIY was
lower for structured than prose (`0.464` versus `0.564`). V3 therefore supports
a narrow structure-versus-prose result, not benefit over no prior or a DRIY
mediation claim.

### 4.3 Confirmatory protocol

Before promoting the result to a paper-level endpoint claim, run a frozen set of
independent task instances totaling the power-plan pair count, with at least
three matched repeats per instance where feasible.
Freeze the card set, source hashes, task contracts, model/backend, measurement
budget, and finalization rule before treatment execution. Predeclare the primary
endpoint and the information-allocation metrics. Include a placebo document if
the paper makes a claim about source-grounded content rather than document
presence alone.

Materialize task selection with `egab prior-cohort`, then materialize the full
pre-registration with `egab prior-freeze`. A launchable report
must bind the study specification, complete initial task workspace trees,
three-arm task artifacts, source snapshots,
execution prompt and tools, launcher, budgets, evaluator/parser, analysis
rules, outcome-blind task catalog/cohort, power plan, pilot gate, and
deterministic within-block arm order to one clean Git commit. Any missing file,
dirty tracked input, stale cohort, underpowered task set, threshold mismatch,
or non-`GO` pilot leaves the study `BLOCKED`.

The confirmatory analysis must include all completed pairs, an exclusion table,
per-seed metrics, paired deltas, and a separate process-metric table. The
current v8c-v10 and Yelp v2/v3 development records must not be silently pooled
with that confirmatory set.

## 5. Discussion

### 5.1 What the method changes

The method changes the order in which an agent spends scarce measurements. A
card turns a broad literature observation into a small decision surface:
identify a factor, name a rival, run a matched test, and revise the belief from
feedback. This is different from appending a survey to the prompt and different
from forcing a preselected scientific model.

### 5.2 Why soft priors matter

A hard controller can improve a benchmark by removing difficult actions, but it
no longer evaluates the same scientific search problem. A fixed equation menu
can produce exact recovery by leaking the answer class. Soft cards avoid both
problems. They make the source-grounded rationale inspectable while allowing
the agent to reject the rationale and explore outside it.

### 5.3 Interpreting mixed outcomes

A prior can be relevant yet misleading, too broad to guide action, or poorly
matched to the task regime. The correct response to a mixed endpoint table is
not to discard the method or hide negative pairs. Report whether the prior
changed measurement behavior, whether the behavior was scientifically useful,
and whether any endpoint change is consistent with that mechanism.

### 5.4 Relation to prompt engineering

The intervention is delivered as text, so it should be compared against
prompt-based explanations honestly. The scientific distinction is the frozen
card protocol: sources, transfer limits, rival explanations, falsification
conditions, and budget-aware tests are recorded before execution. A future
placebo arm can test how much of the effect comes from content versus document
format or verbosity.

## 6. Limitations

1. **Development-scale evidence.** The current release has ActiveSciBench-Chem
   development probes and one Yelp task family with six unseeded v3 blocks. It
   does not establish a general endpoint advantage.
2. **No positive cross-task result.** Yelp v3 is positive for structure versus
   evidence-equivalent prose, but structured trails native search and cross-task
   efficacy remains untested.
3. **Card construction cost.** The current cards are source-grounded and
   task-specific. The reliability and cost of generating them automatically
   are not evaluated here.
4. **Model and runtime dependence.** The skill assumes the agent reads the
   task-local document and feedback in the specified order. The Yelp proposal
   interface exposed no auditable sampling seed, so repeat-level uncertainty is
   descriptive rather than deterministic seeded replication.
5. **Automated review boundary.** The Yelp prior and task screen use automated
   proxy review. This removes a required human gate but does not establish
   domain-expert validity or card-construction reliability.
6. **Task-native metrics.** Exact recovery, RMSLE, and hardened Yelp accuracy
   are not directly comparable and do not cover all scientific discovery
   settings.
7. **Process-measurement limitations.** Yelp v3 primary DRIY floors a fractional
   half-budget to one unit-cost round, and the v1 AST mapper has a known NB-route
   false negative. Full-horizon attribution is therefore diagnostic.
8. **Reproducibility packaging.** Raw transcripts and run directories are kept
   local in the current release. A paper release should provide sanitized
   per-run records, source hashes, and exclusion logs.

## 7. Claim Boundaries

The paper supports the following methodological claims:

- A source-grounded prior can be represented as falsifiable role/rival/test
  cards.
- A document-only prior can guide an open-ended scientific agent without
  defining its legal equation or action space.
- A matched protocol can measure whether the prior changes information
  allocation, rather than relying only on a final score.
- The current development artifacts expose both positive and negative evidence
  and make the remaining uncertainty explicit.

The paper does not support the following claims yet:

- universal endpoint superiority;
- a causal endpoint effect from the current one-pair or exploratory runs;
- cross-task endpoint benefit;
- automatic literature review quality without a separate validation study;
- independent human validation from model-generated review;
- a guarantee that every source-grounded prior is helpful.

## 8. Reproducibility

The repository contains the skill document, the task-specific prior example,
the source list, and offline validation utilities. The minimum reproducibility
package for a paper release should include:

- the frozen task contract for every instance;
- the exact prior document and its SHA-256 hash;
- the evidence-equivalent prose document, its manifest, and visible-word audit;
- model/backend, seed, tool, and budget metadata;
- round-level measurement and feedback records;
- endpoint and information-allocation metrics;
- the frozen power plan and pilot/confirmatory/replication gate reports;
- complete and excluded run tables with reasons;
- the scripts used to produce all reported summaries.

The repository's package and CLI retain the historical `EGAB` identifier, but
the method is named Evidence-Guided Experiment Planning in the paper and skill
interface.

## 9. Conclusion

Evidence-Guided Experiment Planning treats source-grounded scientific insight
as a soft, pre-run prior for an open-ended research agent. Its unit of
intervention is small: a frozen document containing claims, rivals,
discriminating tests, and falsification conditions. The agent remains free to
propose legal hypotheses and to override the prior when feedback disagrees.

The ActiveSciBench-Chem results provide a plausible mechanism signal, while the
pre-registered Yelp v3 pilot provides a positive structure-versus-prose result
on a disjoint endpoint. Native search still performs best on average and the
process evidence does not establish DRIY mediation. Neither surface is a
finished efficacy claim. The next decisive step is a matched, pre-registered
multi-task evaluation that measures information allocation and endpoint quality
separately. This keeps the paper's contribution focused: it is a method for
making scientific-agent starting guidance explicit and testable under a finite
experimental budget; whether it is beneficial is an empirical question rather
than an assumption.
