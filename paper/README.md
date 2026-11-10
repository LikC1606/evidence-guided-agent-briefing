# EGAB paper workspace

Target: a full conference manuscript in four to six weeks, starting 2026-10-18.
This is the current working draft; it is not a submission or a validated method.

Repository navigation (updated 2026-11-10): [current manuscript](manuscript.md),
[experiment records](../experiments/README.md), and
[current collaboration system](../docs/system.md). The experiment index also
records the later 13-target ScienceWorld batch and ALFWorld/database development
campaigns. Those later systems and datasets are separate from the compact
experience arm in this manuscript; their scores are not pooled.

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
Headroom is the instrument, not the claim. The earlier question below is
retained as background.

Earlier question: When does source-derived procedural experience improve a
tool-using agent's correctness or total cost, and which benefits survive new
task families and stronger models?

- [Manuscript](manuscript.md): introduction, questions, and experimental structure.
- [Claim](claim.md): decision record for the tested claim, evidence table, why
  the confirmatory test failed, and what survives (the compact-versus-raw cost
  advantage).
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
  where the collaboration notice sits in the actor prompt decides whether a
  pinned 7B actor keeps executing actions, over nine frozen ALFWorld campaigns.
- [Recomputed notice-placement evidence](results/alfworld-notice-position.md):
  every number in that note rebuilt from the frozen receipts, with
  [machine-readable output](results/alfworld-notice-position.json).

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

By 2026-10-25, the development study must identify a reproducible effect or an
informative, testable mechanism and a specific addition to the nearest work.
Otherwise revise the research question before opening confirmation outcomes.
Target a full draft by 2026-11-15 and a submission package by 2026-11-29.
Venue eligibility and deadlines still need verification.

The weak replication is a negative result for the experience-versus-empty-bank
average-gain claim: only three of twelve targets separated, and the original weak
estimate was inflated by a lower baseline draw. Read by baseline outcome, the
same episodes showed a failure-recovery pattern (compact recovered 14 of 15
baseline failures and broke 2 of 56 baseline successes, both host-budget
terminations). That pattern motivated a pre-registered confirmatory test: 12
unused variations were screened, seven failure-enriched targets were frozen, and
all three arms ran on them (63 episodes). Compact succeeded 16/21 episodes
against baseline's 10/21, rescued 9/11 baseline failures, but broke 3/10
baseline successes with model errors; the target-level test gives p = 0.125 with
one reversal, so the pre-registered decision is `not_supported`. Raw rescued
8/11 and broke 5/10. The descriptive direction survives; the confirmed mechanism
does not. See [failure-recovery-confirmatory.md](failure-recovery-confirmatory.md).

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
