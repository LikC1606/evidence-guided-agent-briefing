# EGAB paper workspace

Target: a full conference manuscript in four to six weeks, starting 2026-10-18.
This is the current working draft; it is not a submission or a validated method.

Research question (revised 2026-10-21): **Under what conditions does
source-derived procedural experience recover a failing host?** The claim, argued
in [claim.md](claim.md) and tested in the [108-episode result](headroom-result.md)
plus its [three-repeat replication](headroom-replication.md), is that experience
is a failure-recovery intervention: it helps on episodes the empty-bank host
fails, does nothing where the host already succeeds, and the recovery depends on
compact delivery. Headroom is the instrument, not the claim; the pre-registered
average-gain test did not replicate, and nine of twelve targets sat at the
baseline ceiling. The earlier question below is retained as background.

Earlier question: When does source-derived procedural experience improve a
tool-using agent's correctness or total cost, and which benefits survive new
task families and stronger models?

- [Manuscript](manuscript.md): introduction, questions, and experimental structure.
- [Claim](claim.md): decision record for the failure-recovery claim, evidence
  table, falsifiers, and the confirmatory design.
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
- [Source-context checks](results/source-context-readiness.md): regression
  coverage and zero-call preparation of one already exposed source trajectory.

## First-week deliverables

| Deliverable | Status |
| --- | --- |
| One paper question and manuscript skeleton | Drafted |
| Nearest-work comparison | Initial evidence recorded; novelty remains open |
| Existing four-arm development table | Recomputed from raw receipts |
| Outcome-independent source/development sampling | Order recorded; proposed first four families, two repeats |
| Published extraction method or explicitly named adaptation | Structural adaptation retained; source-context judge / extraction preparation verified offline; retrieval and persistent presentation pending |
| New pilot configuration and campaign-wide budget | Executable draft; spending ceiling/rates pending |
| New prospective experiment | ScienceWorld headroom study collected (108/108); weak-level replication collected (108/108): primary not replicated; failure-recovery pattern (14/15 rescues, 2/56 breaks) is the proposed claim, confirmatory run pending |

By 2026-10-25, the development study must identify a reproducible effect or an
informative, testable mechanism and a specific addition to the nearest work.
Otherwise revise the research question before opening confirmation outcomes.
Target a full draft by 2026-11-15 and a submission package by 2026-11-29.
Venue eligibility and deadlines still need verification.

The weak replication is a negative result for the experience-versus-empty-bank
average-gain claim: only three of twelve targets separated, and the original weak
estimate was inflated by a lower baseline draw. Read by baseline outcome, the
same episodes support the failure-recovery claim in [claim.md](claim.md): across
the four headroom runs compact recovered 14 of 15 baseline failures and broke 2
of 56 baseline successes, both host-budget terminations. The confirmatory test is
a frozen target set enriched for baseline failure, not more repeats of ceiling
targets.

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
