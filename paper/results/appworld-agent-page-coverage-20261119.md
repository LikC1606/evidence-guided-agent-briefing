# AppWorld pagination coverage and query cursors

Selective pagination used to group coverage separately for each page
size. A small full page could remain flagged after a wider read of the
same query had already covered the successor. The merged policy removes
that gap when the wider read covers the successor's offset range or
returns a short page within it. It requires the same app, endpoint,
path, filters, authentication, and state epoch. The rule changes review
eligibility and feedback. It does not issue or combine API responses.

An independent experimental switch makes reported query scopes callable
as cursors. The actor can choose one and recover the contiguous list
using the original query arguments, reusing observed pages until a
write or stateful read invalidates them. The cursor distinguishes a
short page from a partial read that reached the budget.

## Development split

Each arm ran every one of the 57 official Dev tasks with Qwen3.5-27B,
the shared Guided ReAct prefix, original initial state and native
scorer, and the same model and API budgets. There were no unscored
episodes. The two features were evaluated separately.

| Policy | Task completion | Scenario completion | Cross-app tasks | Reviews | Model calls | API attempts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Selective pagination | 42/57 | 11/19 | 14/21 | 41 | 786 | 3,069 |
| With merged page sizes | 42/57 | 12/19 | 15/21 | 38 | 773 | 3,015 |
| With page cursors | 42/57 | 12/19 | 12/21 | 43 | 798 | 3,498 |

Merging page sizes saves 13 model calls and 54 API attempts. One task
switches from failure to success and one from success to failure.
Cursors are offered on 25 episodes and used on five. The actor calls
them nine times, for four complete reads, four partial reads and one
error. They make 62 of the 3,498 API attempts. The cursor arm wins two
tasks and loses two, and costs more calls in total. It remains an
experimental option.

## Complete official test splits

Only the merged policy advanced to the test splits. Each of the 585
tasks was executed in a fresh native environment and graded. The
matched run reused model outputs through identical prompts and
called the model for a changed continuation. All model turns,
including reused ones, count in the table.

| Official split | Task completion, old to new | Reviews | Model calls | API attempts |
| --- | ---: | ---: | ---: | ---: |
| Test Normal | 130/168 to 130/168 | 198 to 189 | 2,420 to 2,411 | 5,032 to 4,983 |
| Test Challenge | 228/417 to 228/417 | 544 to 542 | 8,059 to 8,055 | 15,897 to 15,947 |

Every task's success flag matched; scenario completion stayed at
35/56 and 60/139. Cross-app completion stayed at 61/90 and 138/261.
The merged policy avoids 11 held proposals and uses 13 fewer model
turns and 176,543 fewer input tokens over the two splits. It makes
one more API attempt net. The original and merged runs reject the
same numbers of attempts before dispatch at the per-cell cap.

The prompt audit records six Normal and ten Challenge episodes with
changed inputs, and another three and two that end at a previously
held proposal without another model turn. The replay issues 17
and 65 live model calls, respectively. There were no infrastructure
errors.

[Protocol](../../research/appworld-page-cursors.md) ·
[Dev coverage audit](appworld-agent-page-coverage-dev-20261119.json) ·
[Dev cursor audit](appworld-agent-page-cursors-dev-20261119.json) ·
[Test Normal audit](appworld-agent-page-coverage-normal-20261119.json) ·
[Test Challenge audit](appworld-agent-page-coverage-challenge-20261119.json)
