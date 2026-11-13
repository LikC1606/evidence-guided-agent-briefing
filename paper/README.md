# EGAB paper workspace

Target: a full conference manuscript in four to six weeks, starting 2026-10-18.
This is the current working draft; it is not a submission or a validated method.

Repository navigation (updated 2026-11-13): [Bidirectional Epistemic Coverage Contracts paper](epistemic-coverage-contracts.md),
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
with `0` verifier LLM calls under Step-0 E2E + Spider + BIRD, outperforming
Native (`491/780`, `p = 1.01e-15`), Free LLM Verifier (`557/780`, `1,067` extra
calls, `p = 0.0328`), and Execution Guard (`562/780`; and `470/580` vs `454/580`,
`p = 0.0009` across the 34-DB CL-BENCH + Spider pool). In an 8-arm orthogonal E2E
factorial on `Gemma-4-31B`, `Backward + Stage` reaches `25/40` (`62.5%`,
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
