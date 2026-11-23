---
id: "0016"
title: Use at least a 7B actor for the primary adviser comparison
status: accepted
date: "2026-11-23"
decided_by: researcher
related:
  - research/decisions/0013-add-egab-to-an-existing-baseline.md
  - research/decisions/0015-egab-advises-the-host-agent.md
---

The researcher considers the 4B actor too small for the main test and requested a model of at least 7B. The new AutomationBench comparison uses a 27B checkpoint on physical GPU 0. Both arms generate fresh trajectories using the same weights and budget. The earlier 4B runs remain available as development evidence; they cannot supply the baseline for the 27B actor.
