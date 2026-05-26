# Agent Brief v2 Template

Use this template to compile an execution-facing brief from the reviewed memo v2.
The brief must be executable without rereading the full memo.

## Task objective

- State the exact downstream task in one or two sentences.
- Keep it aligned with the reviewed memo and free of new scope.

## Brief input contract

- Keep the brief short enough to act as a control input, not a survey.
- Include only what the downstream agent needs to start and pivot correctly.
- Separate macro routes from scalar fine-tuning.
- State the benchmark contract, allowed edit surface, pivot rules, and escalation triggers.
- If the brief would require rereading the memo to know what to do first, simplify it.

## Task context override

- Include this section when `task_context.json` or `task_context.md` exists.
- Treat task context as the benchmark-fit contract, not endpoint evidence.
- State benchmark, metric direction, budget, edit surface, forbidden edits, task regime, known baseline, prior results, failure modes, risk policy, resource limits, and success rule.
- Use task context to decide whether searched methods are applicable to this project; do not hard-code benchmark-specific route preferences in the skill.
- If context and literature conflict, explain the mismatch and choose a safe first probe, repair step, or pivot rule rather than blindly applying the literature route.
- If prior local failures exist, use them to diagnose route fit and feasibility; do not treat them as endpoint proof unless they are comparable replicated results.

## Preferred route

- Name the default route the downstream agent should test first.
- Make this a strong recommendation, not a loose menu item.
- Include: mechanism, concrete editable surface, why it should help under the benchmark budget, evidence IDs, and risk guardrail.
- If evidence is insufficient for a strong recommendation, state that execution is blocked or exploratory.

## Strong route plan

- Rank route families by decision value, benchmark fit, evidence support, implementation risk, and source reliability.
- Mark exactly one primary route unless evidence is too weak.
- Mark 1-2 secondary routes with explicit pivot conditions.
- Mark lower-priority exploratory routes separately.
- Do not let failed sources, generic implementation docs, or weak scholarly metadata increase route priority.
- Use macro-first search order for long-horizon optimization:
  - broad mechanism/framework routes before scalar fine-tuning
  - attention/window/head geometry or other architecture-facing mechanisms before repeated LR-floor or warmdown sweeps when benchmark-safe
  - safe batch/update changes only; avoid increasing per-device batch without local memory evidence
  - at least three route families in the first 10 valid rounds unless benchmark feedback clearly justifies staying in one family
  - if prior same-benchmark feedback exists, do not repeat weak variants from the static prior list unless the new patch changes a concrete mechanism
- Convert evidence into an action plan:
  - Before the next round: compare the current incumbent with task-context constraints, local feedback, and resource limits; choose refine, repair, pivot, or abandon based on that diagnosis.
  - Round 1: smallest reversible patch for the primary macro route.
  - Round 2: refine the winning empirical mechanism, or pivot to the top distinct secondary route if the primary route loses/crashes.
  - Rounds 3-10: maintain route-family diversity and avoid more than two consecutive scalar-only fine-tuning rounds.
  - Round 10+: refine best-so-far while reserving exploration for a distinct macro or mid-level route when progress stalls.

## Local feedback override

- Include this section when `local_feedback.json` or reviewed same-benchmark pilot results exist.
- State that history beats prior: measured local benchmark results override literature route ranking after each valid round.
- List weak variants that should not be repeated and strong variants that deserve early fallback consideration.
- Keep this empirical feedback separate from literature evidence and claim boundaries.

## Allowed alternatives

- List fallback routes that are still evidence-supported.
- Exclude speculative options that were not retained in the memo.
- Alternatives must be ordered; do not present an unordered route checklist.

## Avoid or require strong local evidence

- List routes that are high risk, weakly supported, or likely to break comparability.
- Include broad architecture rewrites, weight tying, EMA/eval swaps, new dependencies, evaluator changes, tokenizer changes, data changes, and multi-mechanism patches unless the reviewed evidence specifically supports them.
- Include per-device batch increases unless local memory evidence or a prior run shows they fit.
- Include repeated scalar-only schedule tuning before macro and mid-level route coverage.

## Metric contract

- Define the metrics that count as success, regression, or non-comparable output.
- Use the reviewed metric evidence rather than ad hoc preferences.

## Required checks

- List the mandatory validations, comparisons, or ablations before claiming success.
- Keep the checks concrete enough to execute directly.
- Require equal-budget replicated downstream runs before endpoint claims.
- Require route-family logging so the brief's route-shaping effect can be analyzed separately from endpoint score.

## Known failure modes

- Summarize the main failure patterns the downstream agent should watch for.
- Prefer failure modes backed by retained evidence cards.

## Claim restrictions

- State what the downstream agent may and may not conclude from resulting evidence.
- Preserve the claim boundaries established in the reviewed memo.

## Escalation rules

- Explain when the downstream agent should stop, ask for review, or reopen literature work.
- Include triggers such as benchmark mismatch, metric ambiguity, or unsupported claims.
