---
id: "0012"
title: Integrate evidence collection and recovery into the agent
status: accepted
date: "2026-11-23"
decided_by: researcher
related:
  - research/decisions/0011-evidence-guided-agent-feedback.md
  - research/automationbench-evidence-agent.md
  - research/evidence-feedback-benchmarks.md
---

# 0012 — Integrate evidence collection and recovery into the agent

The researcher asked to redesign both feedback and evidence collection as
agent behavior and to drop the three branches that differed in what was
appended to a tool result. The previous run changed how often the agent
moved on from a repeated read and did not show a gain in whole-task
completion. It supplies failure traces for development.

The next AutomationBench study compares the original agent with the
integrated agent over whole episodes. Keep the complete published public
suite, its native scoring, and the existing GPU and small-model constraints
from decision 0011. This comparison measures the effect of the complete
system. It does not isolate the effect of individual components.
