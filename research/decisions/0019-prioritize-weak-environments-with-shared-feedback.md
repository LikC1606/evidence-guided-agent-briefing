---
id: "0019"
title: Prioritize weak environments and develop shared feedback
status: accepted
date: "2026-11-25"
decided_by: researcher
related:
  - research/decisions/0006-use-complete-official-benchmark.md
  - research/decisions/0013-add-egab-to-an-existing-baseline.md
  - research/decisions/0015-egab-advises-the-host-agent.md
---

The researcher chose to start development with benchmarks where the
current agent performs poorly. Use their original task trajectories to find
observable failure modes. Implement feedback from native tool requests,
tool results and public contracts in the shared adviser. An environment
adapter translates its receipts into those inputs. The actor retains
control of its calls and final answer.

Use the complete original suite as the audit population. Reuse verified
baseline trajectories where possible and report the number of matched
continuations and any replay mismatches. Require evidence in an independent
environment before claiming that the same feedback improves completion
across benchmarks.
