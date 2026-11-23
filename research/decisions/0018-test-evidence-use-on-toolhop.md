---
id: "0018"
title: Use ToolHop to test how the agent uses earlier tool results
status: accepted
date: "2026-11-23"
decided_by: researcher
related:
  - research/decisions/0013-add-egab-to-an-existing-baseline.md
  - research/decisions/0015-egab-advises-the-host-agent.md
  - research/decisions/0017-use-7b-for-current-adviser-run.md
---

The researcher chose ToolHop for the next 7B study. Its multi-hop queries let us ask whether the agent uses a value returned by one tool as an argument to a later call. Compare the original Free agent with the same agent plus the EGAB adviser on all 995 released queries. Both arms should use Qwen2.5-7B-Instruct, see the same tool descriptions, receive the same native feedback for the same calls, and have the same turn and generation budgets.

The [ToolHop paper, Tables 4 and 11](https://aclanthology.org/2025.acl-long.150.pdf) reports 16.18% answer correctness for this model with native Free function calling and 40.50% with ReAct, a different inference framework. These are the authors' results. At the time of this decision, EGAB had not run a formal ToolHop evaluation.

Keep the [released score](https://huggingface.co/datasets/bytedance-research/ToolHop/blob/b439d7279af359fda46e8117ae4f0245b75f5c6b/code/evaluation_open.py#L166) and separately report how often the agent's own final answer matches: the official scorer can also give credit when the tool reply immediately before the final answer contains the reference answer. To check evidence use, report how often a later argument matches the relevant earlier return value among calls where that dependency can be verified. Report that denominator separately; a matching value alone does not show the adviser caused the action.
