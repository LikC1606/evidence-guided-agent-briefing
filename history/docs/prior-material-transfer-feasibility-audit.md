# Prior-material transfer feasibility audit

Date: 2026-10-05  
Status: repository audit and rebuilt local construction audit complete; model results are separate.

## Decision

The existing cohorts cannot be reused as the confirmatory experiment for the
proposed claim:

> preserving a method's checkable applicability conditions can retain useful
> transfer while reducing harmful transfer when the target regime changes.

The repository does contain a useful development precursor, the
`decision-boundary` cohort. It shows that conditional advice can improve a
closed-menu action choice in some constructed inapplicable states. It does not
test transfer from a source instance, does not require the agent to implement a
method, and contains no source-only transfer baseline. Its own no-material choice baseline shows DeepSeek 29/32 versus conditional 32/32, which does not establish source-to-target program transfer.
It must therefore remain motivating or feasibility evidence.

The next study needs a new task manifest and a new evaluator. Re-running the
old six-family calculation queue, adding repetitions, or changing prose cannot
identify the proposed condition-preservation effect.

## Audit criteria

An eligible task family must satisfy all six criteria before it enters a frozen
development cohort:

1. The target task states its objective, interface, legal actions, and scoring
   rule completely. The experiment must not create a knowledge deficit by
   omitting the target definition.
2. A separate source instance demonstrates that method `M` is valid and useful.
   The source prior must be generated from this instance and must not reveal a
   target hidden answer.
3. Paired target instances differ in one pre-specified applicability condition
   of `M`; all other task contracts are held fixed as far as the domain permits.
4. Correct and incorrect initial candidates are constructed before model
   outputs, independently of experimental outcomes.
5. Applicability checks are public and diagnostic, while hidden labels or
   reference answers remain host-only.
6. The evaluator separates method choice, check execution, final scientific or
   numerical correctness, delivery failure, and cost. A prose verdict alone is
   not a success endpoint.

## Existing artifacts

| Artifact | Complete target contract | Source-to-target applicability change | Candidate states | Public check without answer leakage | Evaluator separation | Decision |
|---|---:|---:|---:|---:|---:|---|
| `hidden-prior` information deficit | No | No | No | Partial | Yes for scalar execution | Reject for new claim |
| mapping/formula factorial | No | No | No | Partial | Yes for mapping fingerprints | Reject for new claim |
| reference components/binding | Yes for the constructed calculation | No; conflict is imposed by briefing/reference records | Yes, but tied to inherited code and reports | Partial | Yes for current/inverse/invalid categories | Reject as transfer study |
| target identifiability follow-up | Yes for the constructed calculation | No; candidates are deliberately seeded against competing references | Yes | Partial | Yes for destination categories | Reject as transfer study |
| `decision-boundary` | Yes for each stated choice task | No source instance or transferred experience | Menu actions only | Yes for task assumptions | Action choice and JSON delivery only | Development precursor |
| DS-1000/PMLB and prior pilots | Varies | No single frozen applicability manipulation | Outcome-dependent or benchmark-native | Varies | Benchmark endpoint only | Background and boundary evidence |

### Why the existing calculation cohorts fail

The hidden-prior and mapping/formula studies intentionally place an opaque rule
outside the target prompt and then supply that rule as material. Their positive
results show that an omitted task convention can be supplied. They do not show
that a method learned on a valid source regime is conditionally transferred to a
complete target task. The `fact` and `boundary` arms also change the direct
availability of the answer, so they cannot isolate applicability preservation.

The competing-reference studies hold a current record and a conflicting
briefing fixed while changing acceptance wording. This is a valid diagnostic of
delivered output under imposed conflict. It does not create a source method with
one changed target premise. Inverse candidates, briefing mappings, and report
values are also deliberately coupled, so a destination change cannot identify
which part of the material caused it.

The `decision-boundary` study is the closest reusable scaffold. Its eight
families have explicit applicable and inapplicable regimes, independent
background and conditional arms, a public two-action menu, and a host-side
witness. However, each regime is a fresh researcher-written multiple-choice
question. The material is not a source trajectory or source success record, and
the action menu makes the endpoint much easier than an open agent task. The
perfect GLM result and near-perfect DeepSeek conditional result therefore
demonstrate feasibility of condition recognition, not general prior transfer.

## Reusable components

The following implementation ideas can be reused after a new protocol is
frozen:

- manifest hashing, append-only schedules, service provenance, and complete
  denominators from `run_decision_boundary.py`;
- explicit `applicable`/`inapplicable` regime records and precomputed public
  witnesses;
- separate primary strict parsing and normalized parsing diagnostics;
- family-level aggregation rather than treating repeated model requests as
  independent tasks;
- hidden host-side checks and classification of valid, wrong, other, invalid,
  and transport outcomes;
- cost fields for prompt/completion tokens and a fixed no-material arm.

These pieces should be copied into a new runner only after the task manifest,
candidate constructors, and scoring rules are frozen. Existing raw manifests
and raw records remain immutable.

## Required new task generator

The new generator should emit one record per problem pair with the following
fields:

```text
pair_id
domain
source_instance
target_applicable
target_inapplicable
objective_contract
interface_contract
source_method
source_success_certificate
applicability_predicate
public_check
fallback_method
correct_candidate
incorrect_candidate
hidden_evaluation
```

The generator must verify before any model call that:

- the source method passes its source certificate;
- both target contracts are complete and differ only in the declared premise;
- the public check can be computed from target-visible data;
- the check does not expose hidden target labels or reference outputs;
- the fallback method is legal and correct in the inapplicable regime;
- both candidate states are valid programs or plans and their correctness is
  known from an independent reference implementation;
- the source material does not contain target-specific constants, labels, or
  answer-bearing examples.

The first implementation should use deterministic synthetic instances with
human-readable metadata. Numerical linear algebra, sampling dependence, and
validation-information tasks remain suitable domains, but they are candidates
for construction, not accepted task families. A domain enters the manifest only
after the above checks pass.

## Required evaluator

The evaluator must record at least five separate endpoints for every request:

1. execution trace: helper call order in the submitted program;
2. `check_action`: whether the public applicability check was attempted and
   what it observed;
3. output compatibility: source/fallback/both/other, without inferring mental actions;
4. `task_correct`: hidden scientific or numerical correctness under the target
   contract;
5. `delivery_valid`: executable/parseable output and budget status.

It must additionally record `candidate_state`, `target_regime`, `arm`, model,
repeat, and token/cost fields. The main contrasts are computed within pair and
candidate state, with all planned invalid and transport outcomes retained:

```text
condition_gain_concrete = L1 - L0
condition_gain_abstract = H1 - H0
condition_by_abstraction = (H1 - H0) - (L1 - L0)
net_vs_none = arm - N
harm_to_correct = P(final_wrong | initial_correct, arm)
repair_of_wrong = P(final_correct | initial_wrong, arm)
```

No contrast may be reported as a population effect until it is replicated on a
held-out problem family. Repeated generations are diagnostic draws, not new
independent tasks.

## Development gate

Before calling DeepSeek or GLM-Flash, the following gate must pass in a local
host-only audit:

- at least six problem pairs are generated across three domains;
- every pair passes the six audit criteria;
- all five arms (`N`, `L0`, `L1`, `H0`, `H1`) are rendered from frozen fields;
- candidate and reference checks pass for both target regimes;
- public probes cannot access host references or hidden fixtures;
- the evaluator distinguishes method choice, check use, scientific correctness,
  and delivery failure on hand-authored cases;
- the planned 480-cell development manifest is complete and hashable.

Failure of any gate means the task family is repaired or removed before model
calls. No task may be selected after observing model outcomes.

## Consequence for the paper

The current evidence can support a narrow statement that explicit applicability
and alternative-action language is a promising intervention in a closed-menu
decision screen, with model- and baseline-dependent gains. It cannot support a
claim that EGAB should generally retain applicability conditions, or that such
conditions improve open-ended agent performance. That stronger statement must
wait for the new source-to-target cohort and a held-out validation set.


## Rebuilt implementation, v0.2

The first builder was rejected before model calls: it reused closed-menu
precursors, changed some estimands, treated finite execution as a success
certificate, and added alternative methods only in conditional arms. Its draft
manifest and v0.1 freeze wording are not experimental evidence.

The replacement creates six new program tasks with constant objectives,
separate sources, matched action information, and exactly appended condition
modules. Local audit passed on 36 target fixtures and 14 hand-authored
assertions. Sources and applicable targets pass the source method; every
inapplicable fixture fails it; the fallback passes both regimes. Both seeded
candidate states are verified independently and fixed across regimes.

Numeric references use latent-coordinate solutions; uncertainty uses separate
scalar formulas; validation checks structure and independently recomputes MSE.
Construction initially exposed a reference problem with nonzero residuals in
ill-conditioned rounded systems; consistent systems corrected it before the
audit passed and before model calls.

Evidence: paper/analysis/results/prior_condition_transfer_local_audit.json.
The runtime child receives no reference answers. Checks are submitted-program
behavior, not generation-time tool use. Uncertainty scoring is finite-data
formula agreement, not coverage; validation scoring is split compliance plus
arithmetic, not deployment improvement. New frozen calls/results are separate
under paper/analysis/results/prior_condition_transfer_raw/.
