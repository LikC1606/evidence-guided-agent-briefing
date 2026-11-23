---
id: "0017"
title: Switch the current AutomationBench adviser comparison to 7B
status: accepted
date: "2026-11-23"
decided_by: researcher
related:
  - research/decisions/0016-primary-adviser-model-at-least-7b.md
---

After reviewing the turnaround of the 27B run on the shared physical GPU 0, the researcher requested a 7B actor. Use Qwen2.5-7B-Instruct BF16 on both arms and rerun the same complete 600-task suite. Keep the task and generation budgets, including the 65,536-token context (2× YaRN from 32,768). Archive the incomplete 27B run separately. Different checkpoints and tool parsers preclude attributing any cross-run difference to model size alone.
