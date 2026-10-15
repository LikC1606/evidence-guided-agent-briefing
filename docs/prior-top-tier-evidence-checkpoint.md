# Evidence requirements for the full research objective

2026-10-06. Objective: a complete paper with evidence and contribution strong
enough for a top-tier submission. The existing rendered manuscript is complete
as a bounded development analysis; this objective is not yet achieved.

## Requirements and current evidence

| Requirement | Current evidence | Remaining work |
|---|---|---|
| Precise contribution beyond existing agent memory work | Direct studies distinguish target, realization, utility and validation requests | Comparative search experiment and closest-work positioning; distinctions alone are insufficient novelty |
| Meaningful endpoint under equal agent budgets | Scientific repair/selection and sequential disclosure cohorts | More task diversity with fixed action/feedback budget; no generic EGAB claim from two blocks |
| Material effect separate from missing specification | Complete task surfaces and sufficient no-report controls | Keep objective/registry/feedback shared in new tasks |
| Tested alternatives and simple baselines | Historical minimum and interval-triggered rules match observed choices | Report simple equal-budget source/target search policies on new datasets |
| Transfer beyond a selected positive case | Two additional composition cohorts expose unstable small effects | New exact datasets with honest same-family/encoding boundaries |
| Complete denominator/provenance | Frozen payloads, strict extraction, independent audits, saved predictions | Audit stage-by-stage proposals/feedback/final choice and preserve failed deliveries |
| Reproducible compact submission | Main/supplement sources, PDF builds, zero-call reconstruction | Integrate new evidence only after complete analysis, then venue format and final claim audit |

No row is satisfied merely by changing its wording. In particular, a complete
PDF and passing reconstruction do not establish a top-tier research contribution.

## Current-state external-task evidence

The dated PMLBmini correction note discusses 14 campaigns/732 arms from another
state. This checkout contains only two campaign roots, v2 and v3-belief-loop.
A fresh invocation of the existing read-only audit verifies 162 arms in 54
matched blocks, with zero source conflicts/gaps. Both use the same three
datasets, three outer folds and three agent seeds; these are not 54 datasets.

Correct outer-test ROC-AUC mean contrasts are:

| Campaign | Blocks | Verified minus no brief | Verified minus free text |
|---|---:|---:|---:|
| v2 | 27 | +0.007300 | -0.000291 |
| v3-belief-loop | 27 | +0.007144 | +0.003963 |

Within v2, verified and free-text means are identical on clean1 and parity5;
verified is lower on analcatdata_lawsuit. In v3, differences favor verified on
all three means, but one dataset is near ceiling and datasets/seeds recur.
The campaigns change agent protocol and are not a randomized replication of
one fixed treatment. These observations do not establish broad EGAB efficacy.
No inner-dev score is substituted for an outer-test endpoint and no old
prediction is rerun. Current audit artifacts:
`paper/analysis/results/top_tier_existing_pmlb_audit/`.

## Closest-work primary-body check

The deep-research helper fails once because its optional PDF dependency is
absent; direct HTTP reads of primary HTML bodies are used as the fallback.
No dependency installation or repeated failed helper invocation is needed.

- *Memory Transfer Learning: How Memories are Transferred Across Domains in
  Coding Agents*, https://arxiv.org/html/2604.14004. The failure analysis
  explicitly identifies domain-mismatched anchoring and false validation
  confidence; the discussion attributes transfer gains mainly to meta-knowledge
  and compares abstraction forms. Thus negative transfer, abstraction, and
  verification caveats are already studied. These are primary-source claims
  in that paper, not independently reproduced results here.
- *Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding
  Agents?*, https://arxiv.org/html/2602.11988v3. The task/trace evaluation reports
  context-file performance, additional exploration/testing, and inference costs;
  the discussion recommends retaining necessary information and testing it.
  Generic “more context may hurt or cost more” is not our novel claim.
- PMLB official corpus description,
  https://raw.githubusercontent.com/EpistasisLab/pmlb/master/README.md, describes
  curated supervised-learning datasets and links the summary table. The table
  at https://raw.githubusercontent.com/EpistasisLab/pmlb/master/pmlb/all_summary_stats.tsv
  supplies exact sizes, feature types and task labels. It establishes available
  numeric regression assets, not their agent difficulty or utility.

These direct reads reinforce the previously recorded overlap in
`docs/prior-material-contribution-reframe.md`. Adding related-work citations
cannot by itself fix an empirical contribution gap.

## Next falsifiable contribution test

`docs/prior-tabular-transfer-protocol.md` fixes a cross-dataset model-search
experiment. Every arm has the same baseline, legal registry, target validation
and two proposal opportunities. Source winner-only records are exact subsets
of full source comparisons; this manipulates retained comparative information,
not just prose/format. Source/target identities precede fitting, materials
precede requests, and target final scores follow all choices. No task is
selected by a treatment win.

The important outcome is not merely whether a report changes a first method.
It is whether that change survives current feedback, changes final error and
beats a same-budget deterministic rule across tasks. Null or negative effects
must remain in the paper. A positive result would still concern a fixed model
registry, not unrestricted agents, retrieval or a full EGAB system.

## Completed search study and the remaining contribution gap

All 140 predictors, 288 episodes and 864 requests are complete. The independent
audit verifies stage legality, fixed feedback, group splits, frozen hashes,
score timing and endpoints; 276 strict final choices deliver. DeepSeek covers
the full twelve-target corpus. Its N/W/F mean normalized MAEs are 0.306129,
0.304970 and 0.302568. Both reports make hist the first choice in 48/48
episodes, versus 17/48 without reports. F-N has five wins, five ties and two
losses. The prespecified fixed forest/svr search gives 0.300441 with the same
two-check budget. GLM's incomplete contrast subsets preclude a full-corpus
quality claim. `docs/prior-tabular-transfer-result.md` retains every task.

Retrospective endpoint accounting adds a concrete diagnosis: F's untested-
candidate gap is 0.010225 and tested-candidate selection gap 0.001370; fixed
forest/svr gives 0.006369 and 0.003099. Thus the fixed rule covers better
candidates despite greater validation-selection error. All six fixed pairs
are retained, with only forest/svr prespecified. Test-label minima are
diagnostic bounds, not usable decisions; no causal mediation is identified.
The standalone analyzer and output are indexed in the paper supplement.

The canonical manuscript now includes the new endpoint table and compact
method/result sections; the supplement retains twelve-task delivery, coverage,
decomposition and complete pair sensitivity. Zero-call evidence reconstruction
passes six main tables, 24 main rows and 243 distinct frozen attestations.

The objective remains unmet: this study demonstrates process/endpoint
separation and mixed comparative-information value, not a superior briefing
method or LLM search policy. A next falsifiable hypothesis is whether source
material about complementary candidate coverage improves a budget-limited
search beyond winner-only/full-table reports and the fixed no-report policy.
It must be constructed from source-only measurements, frozen before new task
outcomes, and evaluated on new targets under the same feedback budget.
Selecting forest/svr using this cohort's test scores cannot validate that
hypothesis. Abstraction, memory transfer and generic negative transfer remain
closest-work overlap, so stronger evidence must explain an incremental
decision benefit rather than merely rename those subjects.

## Completed conditional-coverage test

The source-only portfolio continuation is now executed: eight sources, eight
additional targets, 120 fixed predictors, 256 episodes and 768 responses,
246 strictly delivered final choices. Its independent audit checks source
strata, scores, every stage and feedback payload, group splits and endpoints.
Auto-sklearn 2.0's primary method body confirms that source portfolios and
metadata policy selection are established; the paper now cites it and
disclaims algorithm novelty.

The conditional rule uses svr/extra up to the source median feature count (12)
and extra/hist above it. DeepSeek N/W/F/C means are
0.349235/0.366158/0.358274/0.348343; fixed forest/SVR is 0.345639 and the
conditional rule 0.334999. C barely improves over N and does not beat fixed
search. Its two wins/four losses versus N remain in the manuscript. Every
delivered final choice is a target-validation minimum; GLM coverage is
incomplete and contrasts keep distinct denominators.

Two findings qualify the positive rule mean. Its entire advantage over
DeepSeek C lies on one synthetic Friedman task; the other seven means tie.
Compact source evidence has three exactly tied pairs yielding target means
0.334999, 0.365845 and 0.348343 under the same wide rule. The source optimum
therefore does not identify a robust recommendation. The frozen tie-break
selects the first pair; alternatives are retrospective sensitivity, never
outcome-tuned prospective policies. C's implemented payload includes all
pair-coverage scores and differs from F in content and length.

This advances the question from report-induced search concentration to
source-policy ambiguity and optional agent execution. The full objective is
still unmet: the rule is established AutoML logic, the observed gains are
finite-corpus, the strongest agent/rule gap is synthetic, and a validated
autonomous policy is absent. Repeating score reports or selecting favorable
tied portfolios cannot close that gap. The next study must resolve a
transferable decision uncertainty with source-only evidence and independent
real task families against the same-information rule. Main text and Tables
S10-S13 retain the whole result.

## EEG applicability boundary: completed development continuation

The THINGS-EEG2-derived task admission study is executed, with no LLM requests.
Four 32-MiB member prefixes give 384 training, 128 validation, 128 previously
examined exploratory stimuli and 24 prespecified high-repeat test stimuli.
Both subject directions, all mapper families and destroyed-pairing controls
are retained. Endpoint reconstruction verifies the four arrays, 72 predictions,
18 validation records, 36 intervals and six repetition curves without fitting.

An input-independent template already reaches total correlations
0.908534/0.893259. Centered full ridge reduces normalized RMSE from
0.263152/0.255548 to 0.257567/0.249902 (2.12%/2.21%) at 80 source repeats;
destroying correspondence removes its small advantage while preserving high
total correlation. Four-repeat validation selects the template in both directions.
The post-hoc fixed-map diagnostic holds stimuli and targets fixed: at four source
repeats the mapper is worse, at 80 it is better, with descriptive crossings
10.77/10.05. These target-derived crossings are not source-only usable policies.

Author code supports condition ordering, but MVNN whitening uses both partitions.
Mapper normalization is train-only; the distributed pipeline is not fully
inductive. Full archive integrity, prefix representativeness and broad subject
transfer remain unverified. `docs/prior-eeg-task-admission-result.md` retains
the numerical results and limitations separately from the canonical manuscript.

The next test should ask whether source evidence about observable measurement
conditions improves decisions on new subject pairs beyond a bare recommendation
and a same-information rule. This is a concrete applicability diagnostic,
not an agent prior effect, an EGAB gain or completion of the top-tier-paper goal.

## New-subject EEG transfer: relation persists, threshold fails

The fixed Sub02/Sub04 continuation is complete, with new query indices 24:48,
18 fits, 104 saved prediction-statistic arrays, 100 endpoint records and no LLM
requests. Independent reconstruction verifies the bytes, choices, endpoints
and twelve contrast intervals. Source condition uses the source-only 11-repeat
rule and centered-full alpha 10000; raw validation and the analytic variance
comparator retain exactly their actual decisions.

At 80 source repeats, the condition rule reduces normalized error relative to
raw validation by 1.81%/1.30%. At four repeats it avoids the unconditional
recommendation's 6.83%/3.89% increase. A post-hoc saved-prediction diagnostic
shows that the precise source boundary fails: new crossings are 16.53/14.11,
and the 11-repeat rule harms queries at counts 11-16/11-14. It is not revised
using these outcomes. The near-boundary failure is retained with the positive
endpoint-regime transfer in `docs/prior-eeg-condition-transfer-result.md`.

This narrows the prospective question to transporting method conditions versus
transporting their empirical calibration. It does not establish effective
agent priors or top-tier readiness. New query stimuli and new subjects still
share one dataset, training images and cross-partition upstream preprocessing.
A future intervention must include uncertainty/calibration, new cohorts,
boundary cases and a same-information deterministic rule.

## EEG agent intervention: unidentifiable quality, informative implementation diagnostic

The Sub05/Sub06 free-program campaign is complete at 20 requests. Independent
reconstruction verifies four input prefixes, frozen shared revision payloads,
42 scored prediction sets and final-target exclusion from worker inputs. Sixteen
requests exhaust the token budget, one is transport-unknown, and one complete
program fails the import gate. Only two C revisions deliver, both in the same
direction. All initial states lack complete code; K-N/K-C/S-N/C-N each have
zero complete numerical pairs. This is not a prior null or identified agent gain.
Delivered C gives aggregate .252014 versus template .255098 and the
same-information rule .250805. Its native-unit, flattened-repetition estimator
differs from the source reference's standardized stimulus-mean estimator.

A separately frozen exploratory 2x2 diagnostic reconstructs those actual maps
and checks the ridge scale identity, using eight primary fits and two algebra
checks without LLM calls. A source threshold applied to standardized trial rows
harms 12-repeat predictions by 6.66%/3.60%; native trial rows have mixed effects
versus the reference. Public-calibration convex blending gives reference-method
aggregate .243889/.249911 versus hard-rule .245289/.250805 (0.57%/0.36% lower).
A pure map losing to template does not imply every partial use of its residual
signal loses. The second direction's reference-method r=4/r=12 stimulus
intervals cross zero; calibration/subject uncertainty is not covered.

`docs/prior-eeg-agent-calibration-result.md` retains the entire campaign,
references, factorial table and limitations. This suggests testing source
records that preserve observation units, scale and local decision calibration.
It does not establish that such textual priors help agents, a new blending
algorithm, or top-tier readiness. Reliable delivery, new fixed task families
and a same-information numerical comparator remain requirements. The canonical
paper is not upgraded using this exploratory result.

## New-cohort calibrated use: numerical transfer survives, agent factorial stopped

A separately frozen Sub07/Sub08 study, new query indices72:96, completes18
reference fits and two initial scientific calls. The two full programs are
unavailable through RemoteDisconnected at about120seconds, despite the480-second
client timeout. The registered gate leaves ten factorial revisions unrun; no
material-effect contrast or usage estimate exists. Independent reconstruction
passes four prefixes, public choices, input/target separation and36 reference
prediction sets without refits or model calls. Acquisition implementation fixes
precede numerical extraction and are retained separately from the first manifest.

The prospective calibration recipe gives aggregate0.305427/0.294656 versus
the source hard rule0.306426/0.296708, a further0.33%/0.69% reduction. Rule versus
template improves2.41%/3.35%, but the second direction's full map already
slightly helps at4 repeats, contradicting a universal source cutoff. The actual
numeric policies/limitations now appear in Table S14 and a short main-text
paragraph; numerical value is never substituted for missing agent value.

The preceding four neutral interface checks retain two undisclosed-import-gate
failures and two explicit-contract passes. They fail to predict sustained
scientific request delivery. `docs/prior-eeg-operational-transfer-result.md`
keeps the full stop and reference results. Before another cohort, examine
sustained response delivery such as streaming; do not repeat short canaries
as scientific evidence. One dataset, absent agent factorials and existing
workflow/API-memory overlap leave the full top-tier goal unmet.

## Streamed new-subject intervention: measurable negative material effects

The separate stream probe sustains122.79seconds and executes its synthetic
program; a new Sub09/Sub10 scientific cohort then completes12 requests with
eight valid programs. Both N controls deliver. B-N worsens aggregate error by
2.00%/.39%; the sole complete ID-N contrast worsens1.17% in all three regimes.
D-B is essentially tied/slightly worse, with conditional intervals crossing
zero. I never executes, so estimator-main-effect and factorial-interaction
contrasts remain unidentified. One initial state is valid, the other empty
after the frozen2-MiB stream cap; state-specific interpretation is retained.

Independent reconstruction passes84 prediction sets,12 SSE payload/request
records,4 prefixes and shared revision feedback with zero calls/refits. A
scientific N stream completes at124.02seconds; no causal transport superiority
is claimed. Observed usage totals18556/195995 prompt/completion tokens over11
reported replies; the capped stream is unknown. All primary artifacts stay
frozen. `docs/prior-eeg-stream-transfer-result.md` records complete outcomes.

The program evidence changes the next question. N already performs local
calibration and searches richer affine mixtures, whereas delivered ID faithfully
reconstructs the source full map but loses to N. Source method identity,
historical success and calibration instructions do not by themselves supply
incremental value to a competent data-using baseline. Multiple simultaneous
code changes do not identify search restriction or anchoring as a mediator.
The compact main text and Table S15 retain the negative effects and missing
factorial cells. The next useful-prior hypothesis must address a demonstrably
unresolved decision and independent scientific families, not add more recipe
detail or compare against an artificially weak template. The full top-tier
objective remains unmet.

## Sensor-family method information and unused-participant verification

2026-10-06. A new UCI HAR native/rotated feature-generation family completes
40 fixed requests, with 30 executable programs. DeepSeek native M-N is
+.051653 (2/2) and M-B +.054830 (2/2); all six complete C-M pairs lose.
N already uses invariant quantities, so this is not first acquisition of
invariance. GLM's available development M-B is near zero. Artificial rotations,
reference-based task admission, bundled code/content/length and sparse draws
remain explicit limits. The physical representations are established methods.

A separate protocol then freezes all saved programs before extracting the
official test's 2947 windows from nine unused participants. Zero new requests,
30 agent and four reference fits; every executable program exactly reproduces
saved development predictions. Native DeepSeek M-N remains +.029427 (2/2),
rotated M-N +.046354 (1/2), and all six complete C-M pairs remain negative.
Rotated draw 1 M-B loses .001486; native DeepSeek C-N reverses from +.009640
to -.010577. All ten original failures stay missing. Independent audit passes
76 prediction sets without fits or candidate execution.

Table 7 and Tables S16-S19 retain these positive and negative results. This
is a stronger local case for concrete physical-relation material than source
recipe fidelity alone, but verifies fixed-program participant transfer within
one selected dataset. It does not replicate generation, independently vary
content components, establish broad scientific transfer, or validate EGAB.
The next scientific question is which relationship components add value in an
independent sensor dataset under frozen new generation, not which saved
program or favorable draw to retain. The top-tier objective remains unmet.

## Independent MotionSense component cohort

2026-10-06. A new, performance-unscreened MotionSense acquisition at pinned
author commit completes 48 DeepSeek requests (45 executable programs) across
three draws, two coordinate regimes and N/B/V/R/M/C/P. All 24 participants
and 360 trial files are retained after a pre-fit short-file extraction stop
and a frozen length-based amendment. Train/validation/query windows are
1382/449/921 with participant separation.

The exact method package M gives +.011679 native (3/3) and +.009561 rotated
(2/3) against N; M-B is positive for all five complete pairs. Native M-N
draw 1 loses -.009397, while M-R is mixed (-.001120 native, +.005505
rotated) and M-V is near zero. C-M loses -.007299/-.013205; C-P loses
-.009158/-.003209. Thus the independent dataset supports a smaller local
method-package benefit but does not isolate one relation component or show
monotonic value from more context. Three code errors and missing pairs remain.

All 48 streams are complete terminal responses; 106 prediction sets pass an
independent zero-call audit. Reported prompt/completion/reasoning totals are
92415/399202/308875. This is within-domain replication with one model and
shared training, not a broad selector, causal component study, or EGAB gain.
Table 8 and Tables S20-S23 retain the result and limits. The full top-tier
objective remains unmet: the next requirement is a pre-specified material
selection policy evaluated on independently chosen task families, with a
same-information baseline and broader model/task coverage.

## Representation explanation and matched text intervention

2026-10-06. A frozen post hoc diagnostic completes all twenty original
DeepSeek N/M slots: eighteen executable, two original missing, 54 fits.
All full programs reproduce development predictions; eighteen finite masks
and 72 prediction sets pass an independent audit with no new execution.
HAR native draw 1 M improves .023219 despite fewer invariant columns than N
(101/244 versus 117/247). All five executable rotated MotionSense programs
are empirically invariant; full/invariant-only predictions match despite
unequal N/M quality. Every native M loses under invariant-only masking.
Finite probes include constant columns, and masks/refits do not identify
textual mediation. Tables S24-S25 retain every endpoint and missing slot.

The follow-up 80-slot fact/construction factorial ends in a recorded service stop.
Two models revise all ten DeepSeek parent states with identical feedback.
Each active/control text slot matches words/characters within ten percent.
Five consecutive DeepSeek disconnect/502/503 outcomes precede local closure.
There are 41 started requests, 39 saved terminal records, two interrupted
unknown outcomes, 39 unrun slots and eighteen executable programs. Independent
audit verifies 36 predictions. No complete quadruple exists, so all factorial
effects remain unidentified. O-G has one available pair each on native
HAR/GLM (+.029362), native MotionSense/DeepSeek (-.005580) and rotated
MotionSense/DeepSeek (+.016923); these are mixed sparse local observations.
No failed slot is retried or repaired. Queries are reused, GLM starts
from DeepSeek code, and construction text also conveys physical knowledge.
This does not provide fresh confirmation or independently vary mental states.
Tables S26-S29 retain every planned slot, available pair and known token usage.
DS-Agent primary-body reading also establishes expert-case reuse and joint
delivery/quality evaluation as existing work. The top-tier goal remains open.
