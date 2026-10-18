# Prior Material Analysis Paper Design

**Status:** design freeze v0.1  
**Date:** 2026-10-02  
**Paper type:** analytical / conceptual paper with an outcome-blind validation protocol  
**Scope:** external material supplied to an Agent before or during a budgeted task

## 1. Paper Positioning

This paper should not make EGAB endpoint efficacy its headline claim. It studies
the more general question of how prior material changes an Agent's decision
process:

> What kinds of prior material reduce uncertainty over legal actions without
> preventing the Agent from updating when public evidence disagrees?

The central thesis is:

> Prior material is useful when it is task-local, actionable, falsifiable,
> provenance-bound, and compatible with feedback. Its value comes from how it
> changes action selection and error recovery, not from its length or structured
> rendering alone.

The paper treats a prior as a **decision intervention**, rather than as a generic
increase in context. A prior can improve the first action, identify a useful
measurement, prevent a known failure, or provide a stopping/pivot rule. The same
prior can also create anchoring, verification burden, context competition, stale
knowledge, or information leakage.

## 2. Research Questions

**RQ1. Prior content.** Which epistemic and operational properties of prior
material predict useful Agent actions?

**RQ2. Mechanism.** Does prior material help by changing the initial route,
improving hypothesis discrimination, reducing repeated failures, or improving
feedback-based recovery?

**RQ3. Representation.** When content, token budget, and visibility are held
constant, does structured rendering add value beyond equivalent prose?

**RQ4. Failure.** Under what conditions does prior material become harmful,
ignored, stale, over-trusted, or answer-leaking?

**RQ5. Boundary.** How do task headroom, feedback reliability, context limits,
and verification complexity moderate prior value?

## 3. Formal Scope

Represent a task as `C = (H, O, B, Y, F)`:

- `H`: legal hypothesis and action space;
- `O`: task-visible observations and feedback;
- `B`: compute, time, token, measurement, and retry budgets;
- `Y`: benchmark-native endpoint and direction;
- `F`: forbidden information, hidden labels, evaluator details, and answer paths.

Represent a prior card as:

```text
P = claim + applicability + action + expected_observation
    + rival + falsifier + provenance + uncertainty + freshness
```

The legal action space must remain invariant:

```text
A_prior(s) = A_native(s)
```

The prior may rank or explain routes, but it must not turn an advisory route into
a hard action filter.

The conceptual value estimand is:

```text
V(P) = E[U(policy_after_P, task, feedback, budget)]
       - E[U(native_policy, task, feedback, budget)]
```

where utility combines endpoint quality, search cost, wasted actions, harmful
following, and leakage risk. This is an organizing model, not a claim that the
Agent performs Bayesian inference or that the expression is an identified
empirical law.

## 4. Prior Taxonomy

| Prior type | Primary function | Positive prediction | Main failure mode |
|---|---|---|---|
| Task-local declarative | Supply facts, API constraints, data semantics, or metric meaning | Fewer implementation and interpretation errors | Version drift or wrong regime |
| Procedural | Specify what to try and in which order | Better first action and lower search cost | Premature route fixation |
| Mechanistic | State a candidate cause, rival, and discriminating test | More informative experiments | Correlation treated as mechanism |
| Negative / anti-pattern | Describe common failures or invalid routes | Fewer repeated failures | Valid routes incorrectly excluded |
| Meta-control | Give pivot, stop, abstain, or retain rules | Faster recovery and lower waste | Advice becomes an unconditional policy |
| Exemplar / trajectory | Provide a successful implementation or prior trace | Faster transfer when conditions match | Surface imitation and hidden mismatch |
| Outcome / oracle | Supply hidden labels, answers, or evaluator behavior | Artificially high performance | Leakage; exclude from normal prior |

The paper must report these roles separately. A single document can contain
multiple roles, but a citation count or a long context window is not a prior
quality measure.

## 5. Prior Quality Dimensions

Every retained card should be coded on:

- **Task locality:** similarity of objective, data regime, legal actions, and
  feedback semantics.
- **Actionability:** whether the material maps to a concrete legal action.
- **Discriminativeness:** whether the action separates live alternatives.
- **Falsifiability:** whether a public observation can weaken or retire the card.
- **Provenance and reliability:** source identity, evidence span, and source
  quality; provenance is not proof of correctness.
- **Freshness:** version, temporal validity, and distribution-shift risk.
- **Coverage and granularity:** whether the card covers the active decision at
  the right level of detail.
- **Feedback compatibility:** whether observations can update or override it.
- **Context cost:** tokens, retrieval cost, attention competition, and
  verification burden.
- **Leakage risk:** whether the material exposes an answer or hidden evaluator.

## 6. Mechanism Model

The paper will use the following causal story:

```text
prior material
      |
      v
initial belief / route preference
      |
      v
first action and test selection
      |
      v
public observation and feedback
      |
      v
support / uncertainty / contradiction / pivot
      |
      v
endpoint quality, search cost, and failure risk
```

Three effects must be separated:

```text
content effect   = same task-local content versus no prior
structure effect = structured rendering versus equivalent prose
feedback effect  = true public feedback versus masked or shuffled feedback
```

The expected positive mechanism is early route selection plus later reversible
updating. The expected harmful mechanism is early route selection without
adequate updating.

## 7. Analytical Propositions

**P1: Locality x headroom.** Prior gains should be largest when the task has
meaningful route uncertainty and the prior matches the active regime. Floor and
ceiling tasks should show little observable gain.

**P2: Actionability.** Prior cards containing `apply when`, `do`, and `check`
should change actions more often than descriptive background text of similar
length.

**P3: Falsifiability.** Rival hypotheses, expected observations, and explicit
falsifiers should reduce harmful following after a contradiction.

**P4: Content versus structure.** When information and token budget are matched,
structured presentation should not be assumed to add value. Any structure effect
must be mediated by lower selection cost, better retrieval, or better updating.

**P5: Non-monotonic quantity.** Adding material should produce diminishing or
negative returns when context competition, retrieval noise, or verification cost
dominates additional coverage.

**P6: External feedback.** Objective environment or tool feedback should correct
wrong prior material more reliably than intrinsic self-correction without an
external signal.

**P7: Quality-signaling risk.** Strong provenance and confident wording can
increase adoption of an incorrect card, especially when verification complexity
is high.

**P8: Defeasibility.** A prior that can be demoted, retired, or trigger abstention
should have lower harm than a prior encoded as a hard route constraint while
preserving the same potential positive guidance.

## 8. Evidence Base

The literature synthesis will use five clusters:

1. Retrieval and external knowledge: RAG, RARR.
2. Agent action and feedback: ReAct, Reflexion, Self-Refine, CRITIC,
   Voyager, intrinsic self-correction studies.
3. Context and memory: Lost in the Middle, MemGPT, agent-memory work.
4. Human advice and automation bias: Goddard, Lyell, Bailey, Vasconcelos,
   Vaccaro.
5. Sequential optimization and expert priors: warm-start Bayesian
   optimization and human-expert feedback in BO.

Direct Agent evidence and human-AI analogy must be labeled separately. The
human literature can motivate risks such as automation bias and verification
burden, but cannot be presented as direct evidence about LLM Agents.

The first evidence matrix is in
[`prior-material-literature-evidence-matrix.md`](prior-material-literature-evidence-matrix.md).

## 9. Paper Structure

1. Introduction: prior material is a decision intervention, not merely context.
2. Definitions and boundaries: prior, feedback, memory, tool, oracle.
3. Literature review protocol and evidence matrix.
4. Taxonomy of prior roles and quality dimensions.
5. Mechanism model and analytical propositions.
6. Failure modes: anchoring, overload, staleness, verification burden,
   false provenance, capability floor/ceiling, and leakage.
7. EGAB case analysis as motivating and boundary evidence.
8. Outcome-blind validation protocol and estimands.
9. Limitations and claim boundary.
10. Conclusion.

## 10. Execution Plan

### Stage A: Freeze the analysis

- Freeze the definition and taxonomy above.
- Complete the literature evidence matrix with direct locator, evidence type,
  transfer boundary, and failure mode.
- Mark each claim as `direct_agent`, `adjacent_human`, `repository_motivating`,
  or `proposed`.

Acceptance: no claim in the introduction relies only on a paper title, abstract,
or benchmark result without a stated boundary.

### Stage B: Write the analytical paper

- Expand the English draft from the current abstract and introduction.
- Add the taxonomy table, causal diagram, proposition table, and failure-mode
  taxonomy.
- Add the local EGAB results only as motivating and boundary cases.

Acceptance: the paper does not claim universal endpoint improvement, structural
superiority, or human validation.

### Stage C: Specify the future validation

Use staged matched studies rather than one confounded factorial:

1. content: none, generic, task-local declarative, actionable/falsifiable, and
   misleading prior;
2. rendering: prose versus structured with matched content and length;
3. feedback: objective, masked, and shuffled/noisy feedback;
4. context: length and position perturbations.

Primary estimands are `content effect`, `structure effect`, and `feedback effect`.
Primary process metrics are first-action quality, prior-use rate,
contradiction-to-pivot latency, post-contradiction repetition, and search waste.
Endpoint metrics remain secondary unless the task has verified headroom.

### Stage D: Final claim audit

- Keep oracle leakage outside every Agent-visible workspace.
- Preserve the same legal action space and budget across arms.
- Keep model-based review labeled as proxy review.
- Report harmful, null, floor, and ceiling cases.
- Do not convert a process improvement into universal endpoint superiority.

## 11. Intended Contribution

The intended contribution is a framework and protocol for analyzing prior
material in Agents, not a claim that one document format is universally best:

1. a taxonomy linking prior roles to action mechanisms and failure modes;
2. a decision-theoretic value and harm framing;
3. a causal decomposition of content, format, and feedback;
4. a defeasible prior contract with provenance, applicability, rival, check, and
   falsifier fields;
5. an outcome-blind protocol for future Agent validation.
