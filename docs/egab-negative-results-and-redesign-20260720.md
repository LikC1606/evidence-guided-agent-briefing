# EGAB Negative Results and Complete V12 Redesign

Date: 2026-07-20

## Verdict

EGAB currently has no positive efficacy evidence. This is not yet evidence that
all literature priors are harmful: the two completed V11 tasks each have only
one development replicate. It is enough to stop the current benchmark path,
because Literature Prior failed every required public gate and the run traces
show a repeated mechanism failure.

The main problem is no longer that the prior was not delivered. V11 correctly
gave the agent the full frozen probability vector. The problem is that the
retrieved information had little conditional decision value beyond what the
native agent already knew, while the extra context made decision making longer
and sometimes more conservative.

## Evidence

| Task | Native | Evidence Only | Uniform | Literature | Permuted | Interpretation |
|---|---:|---:|---:|---:|---:|---|
| Landsat V10d | 0.934437 | 0.909859 | 0.670130 | 0.759782 | 0.865199 | Legacy sampled-state design was actively harmful; this motivated V11. |
| Wilt V11 | 0.967025 | 0.942670 | 0.960616 | 0.960046 | 0.967082 | Literature was indistinguishable from Uniform and below Native; the native route already covered the main mechanism. |
| Fault V11 | 0.805985 | 0.793673 | 0.796244 | 0.786908 | 0.790091 | Literature lost to every control. Native, Uniform, and Literature all chose ExtraTrees; the main change was leaf size 2, 3, and 4. |

ESOL was correctly rejected before treatment. Native reduced public RMSE from
`1.771644` to `1.228743` and independently proposed the same RDKit size,
lipophilicity, polarity, hydrogen-bonding, aromaticity, and flexibility
mechanism that the literature prior would have encoded.

Fault also exposes a real cost. Native used about `97k` input tokens, Evidence
Only `129k`, and the prior arms `155k`. The treatment added processing cost
without adding a distinct useful mechanism.

## Why It Failed

### 1. The evidence was not conditionally new

The relevant quantity is not how many papers were downloaded. It is how much
task-relevant information remains after conditioning on the task contract and
the native model's existing knowledge:

`I(Z; E | C_native)`.

For Wilt, Fault, and ESOL, the strongest source-grounded conclusion was already
present in the Native first hypothesis. Generic conclusions such as nonlinear
interactions, class imbalance, scaling, and molecular physicochemical
descriptors are well within the native agent's prior knowledge.

### 2. The factors did not separate decisions

Information can change beliefs without changing the best action. Let `C` be
native context, `E` retrieved evidence, `Z` the latent task state, `H` the open
hypothesis space, and `U(h, Z)` scientific utility. The ideal conditional value
of evidence is

`V(E | C) = E_E[max_h E[U(h,Z) | C,E]] - max_h E[U(h,Z) | C]`.

This value is zero when the same hypothesis is optimal before and after seeing
the evidence, even if the posterior over `Z` changes. Fault illustrates this:
non-affinity, redundant geometry, and heterogeneous regimes all suggested the
same broad action, a nonlinear tree model. The probability vector therefore
changed a hyperparameter rather than the research direction.

### 3. The probability-to-action bridge was underspecified

V11 tells the LLM to maximize expected utility, but it does not state how a
factor's true and false states change the utility of an implementation. The LLM
must invent that bridge. In Fault, it interpreted stronger literature beliefs
as stronger regularization and increased `min_samples_leaf`, which reduced AP.

This is not a probability-calibration bug. Better-calibrated probabilities
would still be ineffective when the factor states do not distinguish actions.

### 4. Uniform Prior is not semantically empty

Uniform receives the same task-specific factor text and evidence as Literature.
At probability `0.5`, statements such as "global affine boundary" and
"heterogeneous physical fault structure" still reveal useful mechanisms.
Thus Literature minus Uniform isolates only the numerical probability
assignment, not the full value of retrieved knowledge. The current experiments
show no benefit from that numerical assignment.

### 5. Evidence and prior duplicated each other

The agent reads the evidence packet before the factor probabilities. Much of
the mechanism is already obvious from the excerpts, so the later probability
vector adds little. Requiring source reads and citation traces also causes the
same context to be processed across several tool turns.

### 6. Task admission checked headroom but not prior value

Fault had endpoint headroom, yet Native already selected the prior-implied
route. Headroom is necessary but insufficient. ESOL shows that the added
route-collision gate catches this failure before an expensive five-arm run.

## System Versus Benchmark Defects

The V11 transport and isolation mechanisms are working: probabilities are
distinct, factor wording is matched, the sampled startup state is absent, and
the agent read the mounted prior. Rebuilding retrieval, storage, hashing, or
the campaign controller will not address the efficacy failure.

The remaining system defects are:

- factors are descriptive rather than decision-separating;
- the action consequence of each state is missing;
- the agent-facing evidence is too redundant and costly;
- no pre-treatment conditional-novelty audit existed for the completed tasks.

The benchmark defects are:

- generic tabular and canonical molecular tasks expose routes already familiar
  to a strong LLM;
- one V11 replicate is enough for a canary stop, not a paper claim;
- V10 Landsat cannot be used as evidence for or against V11 efficacy;
- selecting only on endpoint headroom favors easy native improvements, not
  settings where external sources add knowledge.

## Lessons

1. A valid Bayesian object is not sufficient; the prior must have positive
   value for the downstream decision.
2. Source volume and citation quality do not imply conditional novelty.
3. A factor is useful only when plausible true and false states favor
   materially different experiments or mechanisms.
4. The strongest control is Literature versus Uniform for probability value,
   but the full system effect must also be reported against Native.
5. Extra context is part of the treatment cost and must be minimized and
   reported.
6. Negative route-collision tasks are useful predicted-null controls, but they
   cannot serve as the main efficacy benchmark.

## Complete V12 Resolution

Keep the V11 frozen independent-Bernoulli prior and open hypothesis space. Do
not add online updates, a candidate set, reranking, or an EGAB optimizer.

### 1. Compile decision-separating factors

Each factor must contain only:

- a source-grounded proposition and probability;
- one exact supporting excerpt and locator;
- an algorithm-agnostic consequence if true;
- an algorithm-agnostic failure to avoid if false;
- one observable implication that could falsify its use.

The consequences describe scientific requirements, not named candidate
algorithms. The downstream agent remains free to generate any hypothesis.

### 2. Add two frozen admission checks

Before treatment, require at least one robust factor that:

- is absent from both the visible task contract and Native first hypothesis;
- has a stable non-neutral probability;
- makes its true and false states favor materially different mechanisms.

Freeze the prior before comparing it with Native. The audit may admit or reject
the task but must never rewrite factors using the Native output. Record every
screened task and reason in an attrition table. In the final paper, retain a
small route-collision stratum as a predicted-null test rather than hiding it.

### 3. Replace the agent packet with a compact prior digest

Keep the full papers, repositories, parsed text, hashes, and evidence store
locally for audit. Give the research agent only the frozen factor digest,
targeting at most 1,500 input tokens. Evidence Only receives the same excerpts
without probabilities; Uniform and Literature receive byte-matched factor text.

### 4. Require one explicit Bayes rationale

Before editing code, the agent writes one sentence explaining why its generated
hypothesis has higher expected utility under the factor probabilities than the
native default. This is an audit field, not a controller score and not a
candidate-ranking step.

### 5. Make every control and cost explicit

Every arm records whether it receives retrieved excerpts, factor semantics,
non-uniform probability information, and the task-matched assignment. Reports
must separately estimate evidence, factorization, probability, assignment, and
full-system effects. Prompt bytes, startup-knowledge bytes, input tokens, and
wall time are required cost outputs rather than optional diagnostics.

### 6. Enforce complete multi-round evidence

The mechanism pilot requires two admitted tasks, three seeds, three rounds, and
all five arms. The paper phase requires three tasks, both AutoResearch and
DeepScientist, at least six seeds, and the same complete arm structure. Missing
cells invalidate the block; invalid runs remain in intent-to-treat analysis at
zero normalized utility.

## Next Experiment

Do not run another generic tabular classification or canonical molecular
property task. Use fast, repository- or paper-grounded scientific microtasks
where adjacent literature contains a task-specific mechanism that is not
stated in the public contract and is unlikely to be recalled from generic LLM
knowledge. The evaluator should run in under three minutes and support at least
three research rounds.

Run a small mechanism pilot first:

- two admitted tasks;
- AutoResearch, three seeds, three rounds;
- Native, Evidence Only, Uniform, Literature, and Permuted arms;
- primary metric: normalized best-so-far AUC over the three rounds;
- required mechanism result: Literature beats both Native and Uniform on mean
  early AUC and wins at least two of three seeds on each admitted task;
- secondary metrics: final endpoint, tokens, wall time, factor use, and invalid
  runs.

Only after this 0-to-1 pilot passes should the same frozen tasks be run with
DeepScientist and expanded into the paper-level multi-task block. If Literature
again fails Uniform while the factor is demonstrably novel and
decision-separating, the remaining problem is the LLM action bridge; the main
Bayesian-prior efficacy claim should then be stopped rather than repaired with
more benchmarks.

## Revised Claim

The defensible claim is conditional, not universal:

> A frozen source-grounded task-start prior can improve finite-budget research
> search when the retrieved evidence adds decision-separating information beyond
> the native agent's context, and when that value exceeds the cost of processing
> the prior.

In shorthand:

`observed gain = conditional Bayes value - context cost - decision approximation error`.

This claim explains both the current negative tasks and the conditions under
which EGAB should produce a positive result.
