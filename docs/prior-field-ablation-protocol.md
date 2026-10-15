# Prior-field ablation: action, boundary, check, and update

## Question

This follow-up isolates the operational fields of a prior. It reuses the
frozen decision families from the decision-boundary experiment, but creates a
new schedule and new model calls. Within each task, the action menu, task text,
regime, output format, temperature, token budget, and evaluator are identical.
Only the material fields differ.

The primary question is whether a direct recommendation is enough, or whether
the gain requires an applicability boundary, a public check, and a reversible
update rule.

## Arms

| Arm | Supplied material | Mechanism tested |
|---|---|---|
| `none` | No material | Native action selection |
| `action` | Unqualified action recommendation | Direct route cue |
| `boundary` | Action plus condition and alternative | Decision-boundary discrimination |
| `check` | Boundary material plus a public diagnostic | Check-oriented selection |
| `full` | Check material plus an explicit switch/retire rule | Defeasible update |

The `action` material is the prior experiment's unqualified arm. The
`boundary` material is its conditional arm. The `check` and `full` arms add
new fields to the same conditional material. The check is a textual decision
rule in this closed-menu study; it is not an executed tool call. This keeps the
intervention interpretable and avoids granting any arm privileged evaluator
information.

## Design

- Eight researcher-authored statistical decision families and two regimes per
  family are reused only as a mechanism diagnostic.
- Two independent requests per cell, two models (`deepseek`, `glm-flash`), and
  five arms produce 320 planned calls.
- The schedule, action-label mapping, prompts, and generated materials are
  frozen before new calls. No API model seed is supplied.
- Strict JSON action validity and correct action are primary. Markdown-fence
  normalization is a sensitivity score. Transport failures and invalid output
  stay in the planned denominator.
- The family, rather than the request, is the independent analysis unit. No
  population effect or significance claim is made from 320 calls.

## Predictions and falsifiers

1. `boundary` should improve over `action` primarily in the inapplicable
   regime, with little difference in the applicable regime.
2. `check` should improve over `boundary` only if the diagnostic language
   changes action selection rather than merely lengthening the prompt.
3. `full` should reduce inapplicable-regime errors relative to `check` if a
   stated switch rule matters even without post-action feedback.
4. If all arms are at ceiling, the result is a capability-boundary result and
   cannot support a prior-field claim.
5. If `action` already matches `boundary` and `full`, the conditional chain is
   not identified by this task suite.

This remains a closed-menu mechanism study. It does not establish benefit for
open-ended scientific research Agents, nor does it isolate the semantic value
of a single sentence from its additional context length.
