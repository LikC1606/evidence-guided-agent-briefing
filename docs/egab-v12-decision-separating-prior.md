# EGAB V12: Decision-Separating Literature Prior

## Claim

EGAB V12 tests a conditional claim: retrieved sources can improve finite-budget
research when they add a robust, decision-separating task-start belief beyond
the native agent's visible context, and when that value exceeds processing and
decision-approximation cost.

V12 retains a frozen task-start prior and an open hypothesis space. It does not
define candidates, rerank native proposals, update the prior online, or perform
Bayesian optimization.

## Theory

For native context `C`, retrieved evidence `E`, latent state `Z`, generated
hypothesis `h`, and utility `U`, the relevant quantity is the conditional Bayes
action value, not source count or belief shift alone:

`V(E|C) = E_E[max_h E[U(h,Z)|C,E]] - max_h E[U(h,Z)|C]`.

Posterior probabilities can change while `V(E|C)=0` when the same action remains
optimal. The operational net effect is:

`net value = conditional Bayes action value - context cost - decision approximation error`.

### Frozen Reference-Class Semantics

For a first-seen task, literature cannot prove a hidden task mechanism from topical
similarity alone. V12 therefore permits a task contract to freeze a pre-outcome
context `C0` that is visible to every arm and defines an exchangeability scope.
The inferential target is then `P(Z | C0, E)`, not whether a mechanism appears in
one paper and not whether it can be implemented.

The current implementation is a generalized-Bayes construction:

`logit pi(Z=1 | C0,E) = sum_s a_s(C0) r_s d_s`,

where each independent source contributes once, `a_s` is context-conditioned
applicability, `r_s` is audited reliability, and `d_s` is signed directional
support. The resulting values are evidence-weighted task-start beliefs, not
claimed to be calibrated population frequencies. Source leave-one-out analysis,
source-diversity requirements, probability caps, and abstention bound the effect
of the compiler's approximate likelihood ratios.

`C0` may contain domain, input schema, measurement or generator configuration,
and a declared reference class. It may not contain labels, target values,
residuals, validation or endpoint metrics, hidden identity, endpoint outcomes,
sibling trajectories, or current-run feedback. A single matching paper is not
reference-class prevalence evidence.

## Required Workflow

1. `task-prior-v12` downloads, parses, hashes, and freezes sources.
2. The compiler creates latent factor probabilities and an algorithm-agnostic
   true/false utility bridge for every factor.
3. No treatment arms are generated yet.
4. Run one Native first-hypothesis screen without treatment information.
5. `prior-admission-v12` uses independent local Codex (`gpt-5.6-sol`, `xhigh`) to
   compare the already frozen factors with the task contract and Native first
   hypothesis. It cannot alter the prior.
6. `prior-finalize-v12` records rejection or creates the four core V12 arms when
   at least one factor is source-robust, non-neutral, absent from the task
   contract, and decision-separating. A factor may be absent from Native or may
   oppose the state selected by Native; the latter is corrective prior value,
   not a route collision. The permuted diagnostic is added only when at least
   two admitted factors make assignment permutation identifiable.
7. The agent receives at most one exact excerpt per factor and at most 12,000
   bytes of startup knowledge. Full papers and repositories remain in the local
   evidence database for provenance audit.
8. The agent generates one hypothesis from the open space and records its
   expected-utility rationale and mechanism-level contrast with the Native
   default.

## Commands

```powershell
python egab.py task-prior-v12 `
  --task-contract path\to\task_contract.json `
  --output path\to\frozen_package `
  --overwrite

python egab.py prior-admission-v12 `
  --package path\to\frozen_package `
  --native-hypothesis path\to\native\scientific_hypothesis.json `
  --output path\to\admission

python egab.py prior-finalize-v12 `
  --package path\to\frozen_package `
  --native-hypothesis path\to\native\scientific_hypothesis.json `
  --admission-audit path\to\admission\admission_audit.json `
  --output path\to\v12_task
```

## Controls

| Arm | Retrieved excerpts | Factor semantics | Probability information | Task-matched assignment |
|---|---:|---:|---:|---:|
| Native | no | no | no | no |
| Evidence Only | yes | no | no | no |
| Uniform Prior | yes | yes | no | no |
| Literature Prior | yes | yes | yes | yes |
| Permuted Prior | yes | yes | yes | no |

The resulting estimands are:

- evidence effect: Evidence Only minus Native;
- factorization effect: Uniform minus Evidence Only;
- probability effect: Literature minus Uniform;
- assignment specificity: Literature minus Permuted;
- full system effect: Literature minus Native.

## Experiment Gate

The first 0-to-1 mechanism pilot requires two admitted tasks, AutoResearch,
three seeds, three rounds, and all five arms. Literature must have positive mean
best-so-far AUC against both Native and Uniform and win at least two of three
seeds for each task.

The paper phase requires three tasks, both AutoResearch and DeepScientist, at
least six seeds, and complete multi-round blocks. Invalid runs remain in the
intent-to-treat analysis with zero normalized utility. Input tokens, wall time,
startup bytes, final endpoint, factor use, and invalid-run rate are mandatory.

## Resolved Failure Modes

| Historical failure | V12 enforcement |
|---|---|
| Native already knew the source mechanism | Frozen conditional-novelty audit |
| Different states implied the same action | Required true/false utility separation |
| LLM invented an arbitrary probability-action bridge | Frozen utility consequences plus structured rationale |
| Uniform factor text was mistaken for no information | Explicit component-level estimands |
| Evidence and prior duplicated large context | One exact excerpt per factor and byte limits |
| Extra context cost was omitted | Mandatory byte, token, and wall-time reporting |
| Headroom-only task selection | Robustness, novelty, and decision-separation admission |
| Single-run canaries were overinterpreted | Complete multi-seed, multi-round protocol validation |
| Rejected tasks disappeared | Hash-bound attrition report and predicted-null stratum |

V10 and V11 remain historical negative evidence and replay formats. New efficacy
experiments must use V12 artifacts and admission records.

The clean ecological-interaction package was used to diagnose the missing
reference-class semantics and is development evidence only. It cannot be reused
as a confirmatory efficacy task after this change.
