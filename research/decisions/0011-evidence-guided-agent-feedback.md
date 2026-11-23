---
id: "0011"
title: Study evidence-guided feedback for agent task completion
status: accepted
date: "2026-11-22"
decided_by: researcher
related:
  - research/evidence-guided-feedback.md
  - research/decisions/0007-study-cross-app-agents.md
  - research/decisions/0010-study-next-evidence-read.md
---

# 0011 — Evidence-guided feedback for agent task completion

The researcher set one research objective: improve an interactive agent's
ability to complete varied tasks by guiding its decisions with evidence.
The feedback should help the agent use actual tool observations to make its
next decision, recover from errors, or check whether the task is finished.

This supersedes 0010 as the main direction. The next-read and pagination
experiments supply evidence about specific feedback choices within this
objective. Decision 0007 still anchors the primary evaluation in complete,
unmodified AppWorld splits. Task completion from the native scorer is the
primary outcome. Use small Qwen models and physical GPU 0 for new inference.
