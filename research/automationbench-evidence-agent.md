# Evidence collection and recovery in AutomationBench

Protocol for the redesigned agent, implementation frozen on 2026-11-23.
[Research decision](decisions/0012-integrate-evidence-and-recovery.md).

An interface definition establishes which requests are documented. A
returned resource can establish a fact about the workspace. A rejected
request can identify a missing route, record, or connected application.
The controller keeps these sources distinct. Each tool result gets an
episode-local evidence number. Rows and text omitted from the response
preview remain available through a local read with a path, literal filter,
or offset. This local read carries the source number and the original
row index; the original response stays in the trace.

1. Before work, the agent looks up the required operation. The discovery
   tool searches public API definitions by service, purpose and method.
   A repeated search with the same candidate ranking exposes unseen
   candidates. A native disconnected-service error excludes that service
   from further discovery for the current episode.
2. During work, a route error can trigger another catalog search to obtain
   documented requests. A missing-record error can trigger a list or query
   search so the actor can discover an identifier. These searches count
   toward the tool budget. The actor chooses the subsequent action.
3. For a first attempted PUT, PATCH, or DELETE with a documented GET for
   the same target, the controller holds the write and reads the target
   if the actor has not read it. The actor sees that result before a
   resubmitted write can execute. These checks are scoped to targets with
   that public read interface. Multi-record eligibility and task completion
   still require the actor to use the evidence. A successful call is a
   receipt for that operation; the actor checks the returned fields or reads
   again when the expected effect is unclear.

The policy receives only the official instructions, public API definitions,
and results from its own tool calls. It makes workspace changes through the
native simulator tools. Assertions and hidden expected outputs stay in the
environment and scorer. No task IDs or solutions select policy behavior.

Run on the complete AutomationBench v1.0.6 public suite: 600 original
tasks at `4a8e1061254004d9dac807054eed33fad7d1ff14`, six domains, 100 tasks
each. Both agents use Qwen3.5-4B BF16 with thinking disabled, temperature
zero and seed 42 on physical GPU 0. Keep the same limits of 50 model turns,
100 tool events and 768 generated tokens per turn and the same 30,000-token
prompt cap. The revised agent spends its tool budget on controller lookups,
held proposals and local evidence inspection as well as actor tool calls.
The original agent results are the archived raw episodes from the previous
600-task run. The audit matches each pair to the original task fingerprint
and recalculates the new final state with the native scoring code.
The original and redesigned launches used 14 and 26 concurrent workers,
respectively.

The primary outcome is the paired native strict completion difference over
all 600 tasks. Also report partial credit, model and tool costs, domain
outcomes and contrasting traces. The raw public trajectories informed
development, so the result is evidence on this suite. Tests on an untouched
environment or split are needed to claim broader generalization. The eight
official Simple exercises used during integration do not enter the public
score.

[Policy](../scripts/automationbench_evidence.py) ·
[Runner and scoring audit](../scripts/benchmark_automationbench_evidence.py) ·
Frozen source checksums (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/frozen-v2/sources.sha256`) ·
Full run manifest (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/public/manifest.json`) ·
Run log (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/public.log`)

## Full public results

The run finished with 600 of 600 terminal states and zero infrastructure
errors. Regrading reproduced all 600 new native scores and verified the
original prompt and task fingerprint for each pair. Four unit tests
passed for catalog progression, disconnected services, pre-write checks,
and retrieval from stored evidence.
Paired scores and domain results (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/public/results.json`)

| Metric | Original agent | Redesigned agent |
| --- | ---: | ---: |
| Strict native completion | 7/600 (1.17%) | 8/600 (1.33%) |
| Mean native partial credit | 8.45% | 9.70% |
| Mean model turns | 31.90 | 36.62 |
| Mean tool events | 31.66 | 38.75 |
| Mean input tokens | 426,941 | 430,644 |
| Mean generated tokens | 5,538 | 4,711 |

Seven tasks gained strict completion, six lost it, and 587 tied. The
paired difference was +0.17 percentage points (95% domain-stratified
bootstrap interval −1.00 to +1.33 points, exact McNemar p = 1.00).
Partial credit increased by 1.25 percentage points while the redesigned
agent used 22.4% more tool events.

The controller made 943 automatic catalog searches across 268 tasks. In
134 instances, the actor made a successful request in the next model turn
that matched the method, host, and path template of an offered endpoint.
It made 135 automatic target reads, of which 133 returned data. The
actor made 414 valid retrievals of stored evidence across 89 tasks.
These counts measure what happened in the execution trace. The paired
scores measure the integrated system, including the changes to endpoint
discovery and tool observations.

## What the agent did with the evidence

In Sales task 609, the agent found the Slack channel naming rules at E11
and retrieved them from stored evidence at E12. The request to set the
channel topic returned a 404 at E20. The controller searched the public
catalog at E21 and found `conversations.setTopic`. The agent used that
endpoint successfully in its next turn at E22. It also read, updated and
read back the Salesforce account at E27–E29. Native partial credit went
from 0.50 to 1.00.
Original trace (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/public/sales-609.json.gz`) ·
Redesigned agent trace (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/public/sales-609.json.gz`)

In Finance task 4073, both agents encountered disconnected accounting
apps. The original agent reached Wave invoices on its seventh call.
The redesigned agent's fallback searches surfaced unrelated email and
CRM endpoints at E7, E9 and E11. It reached Wave at E47, and later
notification requests returned payload errors at E55 and E57. Those
errors fell outside the cases that trigger a catalog lookup. Native
partial credit fell from 1.00 to 0.00.
Original trace (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-feedback-20261123/public/finance-4073.json.gz`) ·
Redesigned agent trace (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/public/finance-4073.json.gz`)

In Sales task 511, the pre-write check read the contact at E14 and the
agent retrieved the evidence at E15. The record included a title freeze
note, which also appeared in a separate lookup at E18. The agent still
submitted the update at E19, and the native scorer marked the task
complete. Judging how to apply notes and exceptions remains an actor
decision.
Redesigned agent trace (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-agent-redesign-20261123/public/sales-511.json.gz`)

The failed traces leave two open questions for this mechanism. When an
app is unavailable, can a lookup carry forward the exact business fact
the agent still needs? When an interface rejects a request body, can
its public schema and actual error guide a valid repair? These behaviors
can be checked in the existing traces before another independent
evaluation of task completion.

## Regrade the saved episodes

The command below uses the frozen policy and the archived original
agent traces. It matches the official task fingerprints and recalculates
new grades from the recorded terminal states without invoking the model.

```bash
egab_output=/data/lzh/workspace/outputs/research
egab_run="$egab_output/egab-automationbench-agent-redesign-20261123"
egab_upstream="$egab_output/egab-automationbench-preflight-20261122.eW4WMYDi/upstream"
cd "$egab_run/frozen-v2"
"$egab_upstream/.venv/bin/python" -B -m scripts.benchmark_automationbench_evidence \
  --upstream "$egab_upstream" \
  --previous "$egab_output/egab-automationbench-feedback-20261123" \
  --out "$egab_run/public" --jobs 26 --summarize
```
