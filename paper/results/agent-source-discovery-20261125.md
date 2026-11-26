# Finding and reading the source named in the task

The original Qwen2.5-7B actor completed zero of 600 AutomationBench
workflows. In 234 tasks it searched the public tool catalog at least
three times without an accepted API request. Searching that catalog
returns interface definitions. It does not return the policies, files,
or messages that the workflow may depend on.

The adviser can add one short note when the request explicitly refers
to a procedure, policy, or similar source and two different turns
search documentation before an accepted read. The note cites those
receipts and gives up to two published interfaces that support title
or text search. The source detector and receipt tracking are shared.
The adapter extracts the method, address, and query parameter from the
public definitions. It uses no task IDs or grader data. The native
actor decides whether to search and how to use the results.

## Evaluation on the original AutomationBench suite

The rule triggered on 108 of the 600 archived original trajectories.
We continued all 108 after reconstructing the exact prefix, through
the native receipt with the advisory added. No prefixes diverged.
The comparison uses the original archived control and keeps the
remaining 492 original episodes unchanged. All new inference used
Qwen2.5-7B-Instruct on physical GPU 0. The official scorer regraded
both terminal states for each of the 600 tasks.

| Outcome | Original | With source discovery |
| --- | ---: | ---: |
| Completed workflows, full suite | 0/600 | 0/600 |
| Mean native partial credit, full suite | 1.4011% | 1.4278% |
| At least one accepted API read after checkpoint | 22/108 | 36/108 |
| At least one attempt at a listed lookup | 1/108 | 31/108 |
| At least one accepted listed lookup | 1/108 | 22/108 |
| At least one nonempty listed lookup | 0/108 | 8/108 |
| A returned identifier appeared in a later accepted read | 0/108 | 5/108 |

Partial credit increased in three tasks and decreased in two. The
listed lookup and reuse metrics count observable actions after the
checkpoint. An accepted read can still be a metadata lookup or a
read of an unrelated source. The small partial credit change does not
establish an end-to-end benefit.

## From a listed identifier to source contents

We also tested whether a previously observed location can repair a
failed read. The shared binding records an identifier, location and
receipt. It resolves an identifier only when one compatible location
is present. For AutomationBench, a successful listing supplies a typed
item ID and the public interface declares a read using that ID.
For BixBench, the listing supplies a workspace-relative path with the
same basename as the rejected preview.

| Environment and population | Matched cases | Source contents read | Native task success |
| --- | ---: | ---: | ---: |
| AutomationBench, full 600-episode source discovery comparison | 6 | 2/6 → 4/6 | 0/6 → 0/6 |
| BixBench, 101 archived Python objective episodes | 2 | 1/2 → 2/2 | 0/2 → 0/2 |
| BFCL, 800 original multi-turn episodes | 13 | 0/13 → 10/13 | 0/13 → 2/13 |

For AutomationBench, five cases started from the source discovery
continuation and one from the original trajectory. The audit checked
the archived prefix and regraded all twelve terminal states. The new
note added three successful reads of source contents and lost one
relative to the corresponding archived controls. All six cases had
zero native partial credit in both arms. BixBench's two cases involved
the same workbook basename in different capsules. The small samples
measure read recovery and do not establish cross-environment task gains.
In BFCL, both continuations started from the original actor's prompt
and resumed with the same Qwen2.5-7B service and budget. An audit checked
that all thirteen starting prompts differ by only the cited location.
The read counts require the actor to reach the observed directory and
read the target before the next user turn. Two additional tasks passed
the native grader compared with the fresh control (exact paired
`p = 0.50`). The historical baseline passed one of those two. Replacing
the thirteen archived continuations gives 131/800 for the fresh control
and 133/800 with the note, compared with the historical 132/800.
The exact procedure-reference trigger had no matches in the 642
archived AppWorld instructions across Dev, Test Normal and Test Challenge.

## Replication with the existing BFCL adviser

We scanned all 800 episodes in the newer Qwen2.5-7B-Instruct archive
with the existing EGAB adviser enabled. The unchanged source binding
rule matched ten prefixes. All ten were continued with the location
note on physical GPU 0. The native grader reproduced all 20 archived
and advised outcomes at those forks. The other 790 outcomes come
from the archive.

The actor used the original read operation to successfully read a
file with the cited basename within the same turn in 10/10 advised
continuations, up from 8/10 in the archived control. Native task
completion rose from 3/10 to 4/10 at the forks, with two wins and one
loss. The reconstructed score was 177 → 178 of 800 (two-sided exact
paired p = 1.0). The ten cases contain four distinct file and path
patterns, and seven episode IDs also appeared in the earlier
comparison. This replication supports the local read result with a
stronger actor configuration. The change in whole-task completion
is uncertain.
Matched prefixes, native grades, and results (local archive: `/data/lzh/workspace/outputs/research/egab-bfcl-source-binding-replication-20261125.DuGXaimU/summary.json`)

## Connecting source records to a requested operation

The next intervention cites fields from a populated source receipt and
quotes the operation still requested by the user. It is eligible before
an accepted write. The actor decides which records apply, what evidence
is still needed, and whether to take the action. This experiment uses
the latest matched trajectory for each of the 600 tasks as its source.

The rule found 25 archived checkpoints. Twenty-four had exact replay
prefixes, and one diverged before the advisory and is excluded from
the paired result. The official scorer verified all 48 paired terminal
states.

| Outcome on 24 matched episodes | Prior continuation | With source and operation |
| --- | ---: | ---: |
| At least one attempted write after checkpoint | 10/24 | 9/24 |
| At least one accepted write after checkpoint | 4/24 | 6/24 |
| Mean native partial credit | 0.54% | 4.36% |
| Completed workflow | 0/24 | 0/24 |

Three workflows gained partial credit and two lost partial credit in
this comparison with the archived controls. One sent the required
notifications and left the tracker unchanged. Both branches then ran
again from the 24 exact prefixes with fresh actor responses. Strict
completion remained 0/24 in each branch. The mean native partial
credit decreased from **2.34% to 0.49%**. One workflow gained partial
credit and three lost it. All 48 terminal grades were checked.
The source and operation reminder stays an experimental option.

Across the 600 original task IDs, taking the last audited continuation
for each task yields **0/600** completed workflows and **1.5806%**
mean partial credit, compared with **0/600** and **1.4011%** originally.
Six scores increased and four decreased. This reconstruction retains
the prior trajectory for the replay mismatch and uses the original
trajectory for 475 tasks. The fresh paired comparison did not reproduce
the partial credit improvement from the operation reminder.

The feedback modes remain opt-in. Each attaches advice to existing
tool receipts. The actor chooses the next call.

| Local archive, under `/data/lzh/workspace/outputs/research/` | Evidence |
| --- | --- |
| `egab-source-discovery-20261125.KHfSCINC` | `manifest.json`, `results.json`, `reads-audit.json`, `audit_reads.py` |
| `egab-source-binding-20261125.BXbcsasu` | `evaluate.py`, `audit.py`, `audit.json`, six continuations |
| `egab-source-action-20261125.rhZyrbFS` | `evaluate.py`, `audit.py`, `audit.json`, `full-suite-composed.json`, 24 continuations |
| `egab-source-action-matched-20261125.8tpMHLLv` | `evaluate.py`, `results.json`, 24 fresh pairs |
| `egab-bixbench-file-location-20261125.Glr4eW` | `coverage.json`, `results.json`, four matched continuations |
| `egab-bfcl-source-binding-20261125.DeUdKWbz` | `evaluate.py`, `results.json`, `audit.json`, thirteen matched pairs |

[Source discovery](../../scripts/source_discovery_feedback.py) ·
[Shared bindings](../../scripts/source_binding_feedback.py) ·
[BixBench procedure and results](bixbench-file-location-20261125.md)
