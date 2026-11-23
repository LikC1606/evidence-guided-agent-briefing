# EGAB paper workspace

The research objective is to improve agent task completion through
feedback tied to actual tool evidence. The current AppWorld manuscript
establishes a controlled result for one form of that feedback.
[Research decision](../research/decisions/0011-evidence-guided-agent-feedback.md)
· [Evaluation and experiments](../research/evidence-guided-feedback.md)
· [Independent benchmark comparison](../research/evidence-feedback-benchmarks.md)

The primary paper studies an end-to-end cross-app agent on the original
AppWorld benchmark. At the same review checkpoint and with the same
pagination instruction, adding page receipts increases Qwen3.5-27B
completion from 115/168 to 128/168 on Test Normal and from 204/417 to
226/417 on Test Challenge. The scope-history arm completes 120 and 213.
The full Dev trace audit checks whether the actor reads the indicated
page before acting.
[Audited results](results/appworld-agent-pagination-instruction-20261120.md) ·
[Primary protocol](../research/appworld-pagination-prompt.md) ·
[Manuscript](acl-appworld/main.tex) · [Reproduction guide](acl-appworld/REPRODUCE.md)

Four smaller Qwen checkpoints run the same matched comparison on every
task in Dev, Test Normal, and Test Challenge. The size and generation
comparisons report task and scenario completion, review coverage, and
API and model costs. [Small Qwen results](results/appworld-small-qwen-20261120.md)

Four further checkpoints extend this comparison across Qwen, Gemma, and
Ministral on the same three complete splits. Gemma 4 E4B on Challenge
passes 37 tasks with the receipt, 28 with the pagination instruction,
and 31 with scope history. The eight held-out contrasts against scope
history have scenario intervals that include zero.
[Additional small-model results](results/appworld-additional-small-models-20261121.md) ·
[Execution protocol](../research/appworld-additional-checkpoints.md)

On the complete Dev split, fresh original, compact and omitted example
runs pass 0, 0 and 0 of 57 tasks for Qwen3.5-2B and 2, 2 and 1 for
Qwen2.5-7B-Instruct. The 2B compact arm saves 8.3% of input tokens and
generates 58.6% more output tokens. Automatic successor reads return 24
items across five triggered 2B tasks, all of which repeat the original
action on the next turn.
[Dev controls, trace audit and reproduction](../research/appworld-small-model-runtime.md)

The main receipt policy also runs with page and detail response reuse.
Fixed actor replay on both official test splits and both backbones reduces
native dispatches from 43,546 to 40,113. The actor observations, final
database bytes and task pass flags match across all paired runs.
[Runner and cost evidence](../research/appworld-selective-pages.md#reusing-reads-with-the-explicit-pagination-receipt-policy)

In a separate comparison with a request-count control, page receipts
increase completion from 113/168 to 130/168 on Normal and from 202/417 to
228/417 on Challenge. With the same receipt, reviewing only when a gap
is visible saves 101 and 183 model calls relative to reviewing every
eligible stage and adds 69 and 772 API attempts.
[Selective test results](results/appworld-agent-selective-test-20261119.md)

The runnable `selective-pages` policy combines merged pagination review
with response reuse. The complete replay saves 440 native dispatches
on the two test splits while preserving every task grade of the merged
policy. [Runner and audited results](results/appworld-agent-selective-pages-20261119.md)

Reusing previously read pages saves 121 native dispatches on Normal
and 328 on Challenge with fixed actor decisions. All 642 official tasks
across Dev and the two test splits match their original selective
review observations, API attempts and native grades. [Page reuse replay](results/appworld-agent-observed-pages-20261119.md)

The earlier comparison uses the original AppWorld ReAct code prompt to
study automatic evidence acquisition and response reuse. Automatic reads
with reuse complete five more tasks than generic review on Normal and
two fewer on Challenge. Fixed-code replay isolates 37 and 235 saved API
dispatches, respectively.

[ACL draft](acl-appworld/README.md) ·
[Research decision](../research/decisions/0007-study-cross-app-agents.md) ·
[Frozen protocol](../research/PROTOCOL.md) ·
[Development results](results/appworld-agent-dev-20261119.md) ·
[Test Normal](results/appworld-agent-test-normal-20261119.md) ·
[Test Challenge](results/appworld-agent-test-challenge-20261119.md)

On the complete Dev split, adding page gaps to request counts improves
completion from 32 to 41 tasks, and adding app-level write/read information
scores 31. Selective review with page gaps passes 42 of 57 tasks and 14 of
21 in the cross-app subset. The same trigger with counts alone passes 31
and 10. Compared with always reviewing with page gaps, selective review
saves 42 model calls and adds 37 native API calls. The nine-arm exploratory
comparison includes 513 native grades. [Receipt ablation and selective review](results/appworld-agent-selective-dev-20261119.md)

The [Dev follow-up](results/appworld-agent-commit-dev-20261119.md)
uses a stronger shared ReAct prompt on all 57 original tasks. Adding
page gaps and information about reads after writes raises native task
completion from 32 to 40 against both review controls. The cross-app
subset improves from 12 to 14 out of 21 against plain review. The
[audited results](results/appworld-agent-commit-dev-20261119.json) report
paired differences and observed cost.

The [ECC submission decision](../research/decisions/0001-target-acl-for-ecc.md)
prioritizes ACL 2027, including Findings consideration. The official
[call for papers](https://2027.aclweb.org/calls/main/) lists January 4, 2027
(AoE) as the ARR deadline. The procedural-experience manuscript remains a
separate study; its original schedule is retained below.

The ACL review draft compares review policies on all 1,534 questions of
the official BIRD development split. The execution guard, generic review,
targeted ECC, and independent review achieve 65.19%, 67.73%, 68.06%, and
69.49% execution accuracy. Targeted versus generic gives seven wins and
two losses under the shared trigger (database-level p = 0.1875).
[ACL review draft](acl-feedback/README.md) · [BIRD results](results/ecc-bird-full-20261119.md)

The [budgeted SQL review draft](acl-review-allocation/README.md) uses the
complete BIRD Dev, Spider Test and Spider Dev splits to separate the effect
of allocating review from changes to the reviewer. Receipt priority helps
on the plain BIRD and Spider Test pipelines and loses that advantage on
Qwen drafts in the Spider Dev transfer. The draft includes a BASS rubric
control and same-draft comparisons between the Qwen and Gemma reviewers.
[Protocol](review-allocation-protocol.md) · [Results](results/sql-review-allocation-20261119.md)

The SQLite skill study uses the same complete BIRD split. The installed
skill uses the evidence to filter matches for literal values in the
current database. It scores 1,040 correct answers out of 1,534 in
initial generation, up from 1,036 for the previous lookup. With the
same independent review prompt it scores 1,083 against 1,076
(paired database sign-flip p = 0.39). The optional compact schema scores
1,078 after review and uses 20.47% fewer tokens than the full schema.
The study archives the comparison with timestamp lookup and focused
review as well as the earlier skill variants.
[Skill results](results/bird-sql-skill-20261119.md)

The controlled scale and remapping studies reuse all 232 first proposals
for the follow-up comparison. Independent model review
scores 36/80 after scaling and 21/36 after remapping. Direct rewrite with
the available amount column or lookup dictionary scores 80/80 and 36/36
with additional SQL and no follow-up model calls. [Results](results/ecc-strong-baselines-20261119.md)

The held-out ACS study catches two naturally occurring crosswalk subquery
errors on seven new questions. Targeted feedback and direct repair score
13/14, compared with 11/14 for both the guard and generic review. On eight
fixed faulty proposals, the two methods recover all eight counts, while
generic review recovers four. Direct repair returns the checker count
without asking the actor again. [Results](results/ecc-occupation-holdout-20261118.md)

The scope diagnostic adds 12 LOCuST questions and six ACS PUMS questions.
It checks whether filling in an omitted year or occupation code changes
the answer. The guard and generic policies score 21/36, and targeted
feedback corrects three further answers for 24/36. The rule flags 3/15
wrong guard answers and 0/21 correct ones. [Results](results/ecc-domain-coverage-20261118.md)

The [official statistics pilot](results/ecc-domain-followup-20261118.md)
tests a dictionary check without a migration notice. All three policies
match 11/24 reference answers on 12 new LOCuST questions, with no reviews.
A follow-up on Qwen flags one wrong answer and partially repairs it.
On three earlier mistakes selected for development, targeted feedback
recovers two answers. The study includes ACS samples covering one
published change to the occupation classification.

The code remapping study adds six Spider databases and 18 questions. All
three policies score 21/36 after the swap and 35/36 with the original
codes. Fourteen of the 15 wrong guard answers after the swap match
historical predicates and pass without review. See the
[results](results/ecc-code-remapping-20261118.md) and
[frozen protocol](ecc-code-remapping-protocol.md).

The [evidence selection preflight](results/answer-sensitive-evidence-20261118.md)
tests a separate mechanism: given the query plan and candidate field meanings,
choose the lookup most likely to settle the answer. In 240 constructed
scenarios, it answered 120 rather than 96 with one lookup and matched the
144 answers available with two lookups while making 72 fewer lookups than
fixed order checking. The preflight makes no model calls and does not test
where the candidate meanings come from.

The [retry control](results/ecc-retry-control-20261118.md) extends the unit
change to ten Spider databases outside the prior EGAB pools. After scaling,
the guard, generic retry, and targeted ECC scored 13/80, 38/80, and 59/80.
Generic and targeted feedback use the same trigger and budget limits. The
targeted gain is 26.25 points (database-level exact `p = 0.015625`), mostly
from Qwen3-8B. Without scaling, all three arms scored 80/80.

The [semantic migration comparison](results/ecc-semantic-migration-20261118.md)
adds ECC to a shared cache and execution guard, with identical actor actions
until the first policy intervention. Accuracy rose from 29/60 to 41/60 on
the previously evaluated BIRD migration tasks (six databases, exact
`p = 0.0625`) and from 9/24 to 24/24 on a two-database dollars-to-cents pilot.
The pilot control that retained the original units stayed at 24/24 in both
arms. All three conditions used more actor tokens with ECC.

The earlier [identifier-only comparison](results/ecc-matched-stage-20261118.md)
replaced the guard with ECC and ran the two arms independently. It found
190/222 versus 195/222 under the same starting evidence, with actor actions
already differing before policy feedback in four of the five losses. The
[ECC draft](epistemic-coverage-contracts.md) reports the studies separately.

The repository contains the offline analysis inputs and rollout runner. A
submission package still needs anonymized materials to reproduce the rollouts;
the original evaluation data and full trajectories are in the local run archive.

Repository navigation (updated 2026-11-18): [Bidirectional Epistemic Coverage Contracts paper](epistemic-coverage-contracts.md),
[current procedural-experience manuscript](manuscript.md),
[experiment records](../experiments/README.md), and
[current collaboration system](../docs/system.md). The experiment index also
records the later 13-target ScienceWorld batch and ALFWorld/database development
campaigns. Those later systems and datasets are separate from the compact
experience arm in `manuscript.md`; their scores are not pooled.

The [Bidirectional Epistemic Coverage Contracts (`ECC v2.1`) study](epistemic-coverage-contracts.md)
(completed 2026-11-14) elevates Direction A below into a production, zero-LLM-call
runtime verifier ([`scripts/epistemic_coverage_contract.py`](../scripts/epistemic_coverage_contract.py),
[`docs/epistemic-coverage-contracts.md`](../docs/epistemic-coverage-contracts.md)).
Across `390` unique SQLite tasks on `44` distinct databases (`40` two-stage
schema-migration CL-BENCH tasks + `250` Spider tasks across `33` DBs + `100`
BIRD-SQL Mini-Dev enterprise tasks across `10` DBs) evaluated symmetrically on
`Qwen/Qwen3-8B` (Thinking) and `google/gemma-4-31B-it` (Thinking) (`N = 780` =
`2 x 390` paired evaluations), frozen `ECC v2.1` reaches `575/780` (`73.72%`)
with `0` verifier LLM calls under the mixed protocol, outperforming
Native (`491/780`, `p = 1.01e-15`), Free LLM Verifier (`557/780`, `1,067` extra
calls, `p = 0.0328`), and scoring above the Execution Guard numerically
(`562/780`, `p = 0.0919`). CL-BENCH and BIRD start from step 0 in this pool;
Spider continues from a shared prefix. In an 8-arm E2E comparison on
`Gemma-4-31B`, `Backward + Stage` reaches `25/40` (`62.5%`,
`p = 0.0215` vs Native), while `Full ECC v2.1` cuts SQL queries by `40.92%` and
model tokens by `55.11%` (`20/40`). Every statistic is verifiable offline via
`python paper/analysis/epistemic_coverage_contract.py --check` from the
[recomputed ledger](results/epistemic-coverage-contract-20261113.md) and
[input vectors](results/epistemic-coverage-contract-20261113-inputs.json). This
result applies strictly to structured relational SQLite receipts and leaves all
ScienceWorld and ALFWorld negative findings below unchanged.

The [collaborative ten-agent design](collaborative-frontier-20261111.md) retains
evidence-strength compilation as a conditional method direction and silent
host repair as a natural empirical question. Peer challenges, early-proposer
revisions, 87 public advice/execution pairs and bounded CPU prototypes are
preserved in the [discussion and evidence archive](../artifacts/collaborative-frontier-20261111/README.md).
These research specifications establish no new full-task gain; several finite
backends are covered by ordinary cache, planning or lazy-key controls.

The [second ten-agent screen](novelty-discovery-ten-r2-20261111.md) identifies
data for testing memory-update interference and a narrower SQL measurement
failure question. Neither establishes a new method or task gain. It also
corrects attribution in three cooling cases where placement proposals were
executed as heating. [Reports and portable CPU replays](../artifacts/novelty-ten-r2-20261111/README.md)
preserve the evidence and the limits of these observations.

The [ten-agent discovery screen](novelty-discovery-ten-20261111.md) retains two
conditional mechanism candidates: counterexample-driven scope refinement and
joint question/source selection. An online evidence-dependency study remains a
data-dependent empirical option. No innovation or task gain is established.
[Individual reports and feasibility evidence](../artifacts/novelty-ten-20261111/README.md)
include receipt audits, CPU replay and a constructed SQLite control, with zero
new model calls. The proposed mechanisms are not current system features.

The [five-direction novelty and feasibility screen](novelty-screen-20261111.md)
is complete: five independent agents read primary literature and ran bounded
diagnostics, with 102 local model calls plus native environment probes. No
standalone method innovation passed this screen. Necessary simple controls
explained the apparent benefits of closure, condition checking, corrective
patches and dependency revocation; the broad dual-risk gate has direct prior
work. [Reports and executable evidence](../artifacts/novelty-five-20261111/README.md)
retain the negative outcomes and prompt-template correction. These are
exploratory diagnostics, not new full-task efficacy evidence.

The [2026-11-10 controlled notice-placement result](results/notice-position-control-20261110.md)
is now complete: one common controller on 36 preselected targets gives
absent/front/tail success of 22/36, 23/36 and 0/36. The prespecified front-minus-tail
test supports a placement effect (+63.89 points, p = 2.384185791015625e-7),
while front-minus-absent does not establish a collaboration gain (p = 1).
The complete replacement campaign and the earlier infrastructure interruption
are separately archived; neither is pooled with the historical studies.

The [14B same-task replication](results/notice-position-replication-14b-20261111.md)
is complete: absent/front/tail success is 21/36, 22/36 and 2/36, with 108/108
verified episodes and no infrastructure errors. Front-minus-tail is +55.56
points, exact p = 1.0967254638671875e-5; front-minus-absent remains p = 1.
Five front episodes never acted, so a safe interface or collaboration gain is
not established. The [protocol](notice-position-replication-protocol.md) and
[full archive](../artifacts/notice-position-replication-20261110/README.md)
retain the pre-model freeze, separate smoke, all receipts and offline reproduction.
The paired two-model contrast is descriptive; the reused tasks remain 36,
without cross-family or model-family generalization.
The [earlier preparation](../artifacts/notice-position-replication-preparation-20261110/README.md)
and synthetic software tests provide no model-generalization or collaboration-benefit evidence.

Research question (revised 2026-10-21, after the confirmatory test): **does
source-derived procedural experience improve a failing host's correctness?**
The candidate claim — experience is a failure-recovery intervention and compact
delivery makes it safe — is recorded in [claim.md](claim.md). It was tested in
the [108-episode result](headroom-result.md), its
[three-repeat replication](headroom-replication.md), and a
[pre-registered confirmatory test](failure-recovery-confirmatory.md). The
average-gain test did not replicate, and the confirmatory test returned
`not_supported` (p = 0.125, three compact model-error breaks, one target
reversed). The paper now reports a negative result: the descriptive
failure-recovery direction remains, the confirmed correctness benefit does not.
The host levels change retained history and demonstrations; they do not isolate
model capability or headroom as a cause. The earlier question below is retained
as background.

Earlier question: When does source-derived procedural experience improve a
tool-using agent's correctness or total cost, and which benefits survive new
task families and stronger models?

- [Manuscript](manuscript.md): introduction, questions, and experimental structure.
- [Claim](claim.md): decision record for the tested claim, evidence table, why
  the confirmatory test failed, and the replication-specific online token
  advantage of compact over raw.
- [Decision-point review corrections](decision-point-review-corrections.md):
  current method and evidence interpretation for the separate frozen feedback
  manuscript; the historical manuscript bytes remain unchanged.
- [Protocol](protocol.md): hypotheses, controls, accounting, and decisions still
  required before new model calls.
- [Development evidence](results/development.md): a verified reconstruction of
  eight existing continuations, not eight new experiments.
- [Machine-readable evidence](results/development.json): counts, deltas, input
  identities, and the limits of the development table.
- [Pilot task order](pilot-task-order.json): outcome-independent source and
  development ordering from public train IDs; no confirmation allocation.
- [Executable pilot](pilot.md): fixed extraction adaptation, four-arm full-task
  launcher, offline preflight, and explicit live funding inputs.
- [Readiness checks](results/pilot-readiness.md): offline and zero-provider native
  verification; these are not prospective task-performance results.
- [Published-baseline parity](reasoningbank-parity.md): verified method
  differences and offline public-source judge / branched-extraction preparation.
- [ADAS and AFlow sweep](baseline-sweep-adas-aflow.md): the EGAB channel on two
  search-over-code frameworks; neutral on AFlow once rate-limited scores are re-measured,
  suggestive for ADAS with one proposal per arm.
- [Source-context checks](results/source-context-readiness.md): regression
  coverage and zero-call preparation of one already exposed source trajectory.
- [Notice placement claim](alfworld-notice-position.md): a small-paper candidate;
  nine frozen ALFWorld development campaigns show layout-associated action
  failures in a pinned 7B actor. Actor implementations also vary, so these
  campaigns do not isolate a causal position effect.
- [Recomputed notice-placement evidence](results/alfworld-notice-position.md):
  every number in that note rebuilt from the frozen receipts, with
  [machine-readable output](results/alfworld-notice-position.json).
- [Controlled notice-position protocol](notice-position-control-protocol.md):
  an absent/front/tail comparison with one common controller; historical
  campaigns are excluded from its primary analysis.
- [Controlled notice-position result](results/notice-position-control-20261110.md):
  108 complete episodes, action-execution diagnostics, full attempt costs and
  [machine-readable statistics](results/notice-position-control-20261110.json).
- [Same-task 14B replication](results/notice-position-replication-14b-20261111.md):
  108 verified episodes, the prespecified within-model contrast and secondary
  paired cross-model description, with [statistics JSON](results/notice-position-replication-14b-20261111.json).

## First-week deliverables

| Deliverable | Status |
| --- | --- |
| One paper question and manuscript skeleton | Drafted |
| Nearest-work comparison | Initial evidence recorded; novelty remains open |
| Existing four-arm development table | Recomputed from raw receipts |
| Outcome-independent source/development sampling | Order recorded; proposed first four families, two repeats |
| Published extraction method or explicitly named adaptation | Structural adaptation retained; source-context judge / extraction preparation verified offline; retrieval and persistent presentation pending |
| New pilot configuration and campaign-wide budget | Executable draft; spending ceiling/rates pending |
| New prospective experiment | ScienceWorld headroom (108/108), weak replication (108/108), failure-enriched screening (36/36) and confirmatory batch (63/63) collected; both pre-registered tests negative (replication p = 0.25; confirmatory p = 0.125, decision `not_supported`) |

The original plan set 2026-10-25 as the checkpoint for a reproducible effect or
an informative, testable mechanism and a specific addition to the nearest work.
That checkpoint is historical; the corrections and controlled-study protocol
above record the subsequent direction. The planning targets remain a full draft
by 2026-11-15 and a submission package by 2026-11-29.
Venue eligibility and deadlines still need verification.

The weak replication is a negative result for the experience-versus-empty-bank
average-gain claim: only three of twelve targets separated, and the original weak
estimate was inflated by a lower baseline draw. Independent episodes are aligned
by target and repeat index: rescue/break counts describe discordant outcomes,
not causal changes to the same failing trajectory. Under this pairing, compact
succeeded in 14 of 15 pairs with baseline failures and failed in 2 of 56 pairs
with baseline successes, both host-budget terminations. That pattern motivated
a pre-registered confirmatory test: 12
unused variations were screened, seven failure-enriched targets were frozen, and
all three arms ran on them (63 episodes). Compact succeeded 16/21 episodes
against baseline's 10/21, with 9/11 rescues and 3/10 breaks under index pairing;
all compact breaks were model errors. The target-level test gives p = 0.125 with
one reversal, so the pre-registered decision is `not_supported`. Raw had 8/11
rescues and 5/10 breaks. The descriptive direction remains; a causal recovery
mechanism is not confirmed. See [failure-recovery-confirmatory.md](failure-recovery-confirmatory.md).

## Reconstruct The Development Table

Run from the repository root with the existing external raw evidence available:

```bash
.venv/bin/python -B paper/analysis/development_evidence.py \
  --run /path/to/appworld-bulk-content-live-20261017/run-v1 \
  --out paper/results --check
```

Without `--check`, the output directory must not exist. The command verifies
the original plan, archived identities, provider receipts, actions, and score
aggregates through the existing analyzer. It starts no environment, model,
network request, or scorer. Raw data remain external; the committed table is
not a self-contained replication package.

The [older manuscript](../history/paper/README.md) is historical diagnostic
material. Its claims and results are not automatically inherited by this paper.
The [research status](../docs/RESEARCH_STATUS.md) records existing results and
stopped branches.

An identified archive-reuse issue is the old main manuscript section 5.1
bootstrap intervals: it labels benefit-oriented intervals as loss differences.
For lower-is-better loss, F-minus-N should be [-0.008070, +0.000272] and
fixed-minus-F should be [-0.015288, +0.014878]. The archived bytes remain
unchanged; none of that table is used in the new development evidence.

## Reconstruct The Pilot Task Order

Only the public train ID list and metadata from two existing reports are read:

```bash
.venv/bin/python -B paper/analysis/prepare_pilot.py \
  --train /path/to/appworld-readiness-20261016/runtime/data/datasets/train.txt \
  --census /path/to/appworld-existing-trajectory-audit-20261017/census.json \
  --readiness /path/to/appworld-readiness-20261016/readiness.json \
  --out paper/pilot-task-order.json --check
```

The first three ranked eligible families are reserved for source collection;
the remainder form the development order. The budget determines a prefix
length before new calls. These quotas calibrate feasibility, not statistical
power. Existing live/manual-source families are excluded, but prior instruction
exposure is not claimed absent. The manifest is not executable until its open
configuration and cost fields have been fixed. The subsequent
[pilot configuration](pilot-config.json) now specifies a proposed prefix and
repeats; the original task-order artifact remains the original sampling record.
Funding is still absent. See the [execution instructions](pilot.md) for the
zero-provider preflight and the exact live requirements.

The structural draft is not the main paper's published memory baseline. The
[parity review](reasoningbank-parity.md) identifies the missing query/feedback,
judge, semantic retrieval, persistent memory, and accumulation. A separate
offline source-context component now restores the judge/extraction input flow;
it has not replaced or silently changed the original pilot plan.
