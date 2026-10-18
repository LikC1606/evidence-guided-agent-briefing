# EGAB Paper Storyline

## Core claim

EGAB is an outer control layer that improves autonomous scientific-agent
efficiency under a fixed non-oracle budget. It allocates limited evidence to
decisions that are still unresolved and prevents a contradicted or unsupported
prior from continuing to consume the search budget.

One-sentence thesis:

> With the same agent, task, public feedback, evaluator, seed, and budget, an
> EGAB-wrapped agent reaches useful scientific decisions with less wasted search
> than a matched unwrapped agent.

## Problem

Final fit error hides the cost of getting there. An agent may repeat a settled
measurement, fail to test a control that separates live hypotheses, keep a weak
candidate, or follow a prior after feedback has contradicted it. EGAB therefore
optimizes the sequential workflow, not only the final equation.

## Method

1. **Evidence card.** Convert frozen source evidence and task constraints into a
   falsifiable, provenance-bound card with a role, rival, test, and failure
   condition.
2. **Public-feedback state.** Update only from agent-visible actions and
   observations. Card influence decays, backs off, or becomes inactive when it
   is contradicted, exhausted, or inapplicable.
3. **Candidate routing.** Keep an incumbent, evidence-guided candidates, and an
   outside-prior option so the agent can continue legal exploration instead of
   being locked to one route.
4. **Lifecycle gate.** Continue while a test is worth its cost; retain useful
   candidates; reject unsupported routes; terminate when the quality and
   evidence gates pass; and preserve abstention or failure when they do not.

The downstream agent still chooses and executes legal actions. EGAB does not
filter the action space, reveal hidden labels, expose endpoint results, or fix a
candidate equation.

## Evaluation

Use matched runs with the same task, agent/model, tools, evaluator, public
feedback, seed, retry policy, and budget. The four-arm design is:

| Arm | Purpose |
|---|---|
| `NATIVE` | Unmodified agent reference |
| `EVIDENCE_PROSE` | Evidence-content control |
| `STATIC_CARDS` | Tests falsifiable evidence representation |
| `ADAPTIVE_PRIOR` | Tests public-feedback adaptation and candidate routing |

The primary new contrast is `ADAPTIVE_PRIOR` versus `STATIC_CARDS`; the other
contrasts separate content, representation, and total effect. Development-only
legacy policy-IR and static Yelp results must not be presented as adaptive
efficacy evidence.

## Primary metrics

- **Cost-to-success:** experiments, simulator calls, or fit credits needed to
  cross a fixed quality threshold.
- **Fixed-budget utility:** final quality after the same budget is exhausted.
- **Search waste:** repeated settled tests, post-contradiction repetitions,
  invalid actions, and cost spent after a gate is satisfied.
- **Decision reliability:** useful-candidate retention, unsupported decisive
  choices, harmful selections, pivot latency, and explicit abstention/failure.

Report paired task-level differences, uncertainty intervals, exclusions, and
heterogeneity. Retries are lineage, not independent replications. A process
gain without a matched endpoint gain is a workflow-efficiency result, not proof
of universal scientific performance.

## Paper structure

1. Problem: autonomous agents waste scarce search and fitting budget.
2. Method: evidence cards, public-feedback adaptation, and reversible routing.
3. Protocol: matched arms, equal budgets, legal-action preservation, and
   outcome-blind evaluation.
4. Results: cost-to-success, fixed-budget utility, search waste, and decision
   reliability.
5. Case studies: ActiveSciBench-Chem and later benchmark families as validation
   environments, not as the contribution itself.
6. Limits: heterogeneous endpoints, proxy review, development-only artifacts,
   and no unsupported cross-task generalization.

## Boundary sentence

EGAB improves autonomous-agent optimization efficiency by allocating limited
evidence to unresolved decisions and making prior influence reversible when
public feedback says the route is wrong.

## Current status

The interface, artifact contract, and matched-study protocol are specified, but
the adaptive efficiency effect is not yet established. The required gaps,
acceptance criteria, and ordered execution plan are tracked in
[`PAPER_GAPS_AND_NEXT_STEPS.md`](PAPER_GAPS_AND_NEXT_STEPS.md).
