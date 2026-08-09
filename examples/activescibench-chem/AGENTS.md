# Evidence-Guided Experiment Planning Prior

<!-- prior_bundle_hash: sha256:687c6595e719adbc7f5bbab727d5a99cc487d6a4dbad42031f5ecf018069ead3 -->

Objective: Allocate twelve measurements to distinguish task-local enzyme-rate effects without restricting the legal equation space.

This is a source-grounded soft prior. Keep the complete legal hypothesis
and action spaces open. Observations and the task contract override this
document. Use routes outside these cards when feedback supports them.

## Runtime Contract

- Read before every decision: program.md; run_contract.json; feedback_history.json.
- Budget: 12 measurements.
- Finalization: After the 4+4+4 measurement schedule, submit a final action instead of another experiment.
- Preserve a common reference and use matched contrasts when feasible.
- The experiment harness records card state changes and observation references in a verifier-side ledger.
- Reserve a challenge or held-out check when the budget permits.

## Prior Cards

### E001: Enz is the task's enzyme-loading control.

- Sources: S001, S003.
- Transfer: source reliability high; task fit moderate; uncertainty moderate.
- Claim: Within a stable local assay regime, matched rate is approximately proportional to enzyme loading.
- Rival: Loading changes aggregation, saturation, assay state, or another interaction, so proportional scaling fails.
- Applicability: Enz is exposed and can be varied independently; Measurements refer to a comparable assay time or steady-state regime.
- Cheapest test: Measure low, reference, and high Enz at otherwise identical conditions (cost 3); expect Stable rate-to-loading ratios support local proportionality.
- Falsify with: Valid matched rate-to-loading ratios disagree beyond measurement tolerance; A repeated contrast shows systematic curvature or time dependence.
- Abstain when: Enz is not an enzyme-loading variable; The feedback cannot distinguish assay time or measurement validity.

### E002: C_A, C_B, and C_P are separate concentration-like controls whose causal roles remain unresolved.

- Sources: S001, S003.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: An active substrate-like control may show diminishing rate increments as its level increases.
- Rival: The control is null, locally proportional, sigmoidal, time dependent, or active only through an interaction.
- Applicability: The selected control can be varied while the other conditions remain fixed; At least three identifiable levels fit within the remaining budget.
- Cheapest test: Use a shared reference plus two informative non-reference levels for one concentration-like control (cost 3); expect Successive matched increments distinguish saturation from null or local proportionality.
- Falsify with: Repeated matched measurements are null; A proportional, sigmoidal, or time-dependent rival predicts a held-out level better.
- Abstain when: No concentration-like control is independently adjustable; The budget cannot identify a nonlinear pattern.

### E003: C_I is labeled inhibitor-like by the task interface, but its mechanism is unknown.

- Sources: S001.
- Transfer: source reliability high; task fit low; uncertainty high.
- Claim: Increasing an applicable inhibitor-like control can attenuate matched rate.
- Rival: The control is null, activating, or inhibitory only in a substrate-dependent regime.
- Applicability: C_I is independently adjustable; A fixed reference chemistry is available.
- Cheapest test: Measure zero, intermediate, and high C_I at a fixed reference chemistry (cost 3); expect A repeatable matched decrease supports attenuation without identifying its mechanism.
- Falsify with: Valid rates remain stable across the accessible C_I range; The direction reverses in a replicated matched contrast.
- Abstain when: C_I is not an inhibitor-like control; The effect cannot be separated from a changing substrate condition.

### E004: T is the task's temperature-like control.

- Sources: S001, S002.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: Temperature may produce a smooth, nonconstant, and curved matched rate response over the accessible range.
- Rival: The accessible range is locally linear or null, or apparent curvature is caused by time-dependent thermal inactivation.
- Applicability: T is independently adjustable; Assay duration and other chemistry can be held comparable.
- Cheapest test: Measure a reference plus low, intermediate, and high T at matched chemistry and assay timing (cost 4); expect Multiple levels distinguish a local line from curvature and expose an apparent optimum.
- Falsify with: A repeated matched null across the accessible range; A local linear or explicit time-inactivation rival predicts the held-out temperature better.
- Abstain when: T is not temperature-like; Temperature and exposure duration are confounded.

## Decision Rule

1. Mark inapplicable cards dormant before allocating measurements.
2. Prefer the affordable experiment that best separates an important unresolved claim from its rival.
3. Do not continue a supported card without residual, challenge, or interaction evidence.
4. Demote or retire a card after valid contradictory feedback; do not repeat it without a recorded reason.
5. Do not assign a nonlinear shape or interaction without an identifiable design.
6. Finalize when required and record unresolved uncertainty instead of issuing another experiment.

## Sources

- S001: Robinson (2015), Enzymes: principles and biotechnological applications. https://pmc.ncbi.nlm.nih.gov/articles/PMC4692135/
- S002: Arcus et al. (2016), On the Temperature Dependence of Enzyme-Catalyzed Rates. https://doi.org/10.1021/acs.biochem.5b01094
- S003: Rendon and Pardo (2025), Time-Dependent Kinetic Complexities in Enzyme Assays. https://pmc.ncbi.nlm.nih.gov/articles/PMC12108978/
