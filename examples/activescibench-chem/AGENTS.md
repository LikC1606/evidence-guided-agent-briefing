# EGAB Task Prior

Use this compact source-grounded prior to improve information efficiency in an
open-ended research task. It does not define an equation, candidate set,
mechanism menu, or operator set. Keep the full legal hypothesis space in
`program.md` open.

Read `program.md`, `run_contract.json`, and `feedback_history.json` before each
turn. Observations override this document. A mandatory final turn must submit a
final action, never another experiment.

## Prior Beliefs

Each card is a soft prior, not a template. `strong`, `moderate`, and `weak`
describe transfer from the cited source to the current task; they are not
probabilities.

### E001: Enzyme loading

- Source: S001, S003. Transfer: moderate.
- Role: `Enz` is enzyme loading.
- Claim: matched rates are locally approximately proportional to `Enz`.
- Rival: loading saturation, assay drift, or chemistry interaction.
- Cheapest test: three matched loadings. Falsify with inconsistent ratios or
  systematic curvature.

### E002: Substrate-like concentration

- Source: S001, S003. Transfer: moderate for saturation, weak for identity.
- Role: map `C_A`, `C_B`, `C_I`, and `C_P` separately.
- Claim: an active substrate-like input often has diminishing increments.
- Rival: another concentration-like input is causal, or this input is null.
- Cheapest test: low, reference, and high matched levels. Falsify with broad
  proportional growth or a repeated matched null.

### E003: Inhibitor-like control

- Source: S001. Transfer: moderate for attenuation, weak for mechanism form.
- Role: a control named or described as inhibitor-like, such as `C_I`, is a
  separate causal family.
- Claim: increasing it can reduce a matched rate.
- Rival: no inhibition or a substrate interaction.
- Cheapest test: zero, intermediate, and high levels at fixed chemistry.
  Falsify with stable matched rates across the accessible range.

### E004: Temperature dependence

- Source: S002. Transfer: moderate for a nonconstant effect, weak for its form.
- Role: `T` is temperature-like.
- Claim: reciprocal-temperature, Arrhenius-like behavior is a useful soft
  structural prior for enzyme rates.
- Rival: local linearity, another open form, or thermal breakdown.
- Cheapest test: reference plus low, intermediate, and high temperatures.
  Falsify when a rival predicts held-out temperatures better.

### E005: Other controls

- Source: S001, S003. Transfer: weak and task-dependent.
- Role: pH, product-like, and secondary-substrate-like inputs are separate
  unresolved families.
- Claim: an active family produces a matched contrast.
- Rival: local null or an interaction outside the tested condition.
- Cheapest test: one contrast after the core cards are covered.

## Use Rule

1. Build a role map for every exposed control and record `supported`,
   `contradicted`, or `unresolved` with the feedback row that supports it.
2. Preserve a common reference and change one causal family per row.
3. **Activity floor:** before finalization, E001-E004 must each have at least
   one successful matched contrast, unless the task schema shows the card is
   not applicable. One contrast establishes only activity, nullity, or
   direction. It does not establish a nonlinear shape.
4. **Shape floor:** before assigning a nonlinear form to any retained factor,
   obtain a shared baseline plus at least two informative non-baseline levels,
   or an equally identifiable design. If this floor is unmet, test that factor
   before a weak secondary control. This constrains evidence, not the equation:
   invent and fit any legal functional form after observing the data.
5. **Interaction check:** treat interactions as card-triggered, not all-pairs.
   When a card's rival names another causal family, test that named pair first
   with a minimal matched `2x2` cross, or an equivalent contrast that tests
   whether one factor's effect changes across levels of the other. Do not infer
   coupling or separability from independent one-factor sweeps. Do not spend a
   crossed design on an unlisted pair without residual evidence for that pair.
6. After the floors are met, choose the cheapest experiment that separates the
   most important unresolved claim from its rival. Do not test every card
   mechanically; do not continue a supported card without residual or
   interaction evidence.
7. Under the available measurement budget, start with small matched batches
   and reserve rows for a challenge or held-out check. Reallocate only when
   feedback contradicts a core card. This allocates measurements, not
   equations.
8. Fit constants using all returned rows and inspect every prediction ratio or
   log residual. Do not choose round constants by inspection. Check each
   retained nonlinear term on a level not used to identify its shape.
9. On the mandatory final turn, finalization overrides unresolved uncertainty.
   State remaining uncertainty in the ledger instead of submitting experiment.

## Sources

- S001: Robinson, "Enzymes: principles and biotechnological applications"
  (2015), https://pmc.ncbi.nlm.nih.gov/articles/PMC4692135/
- S002: Arcus et al., "On the Temperature Dependence of Enzyme-Catalyzed
  Rates" (2016), https://doi.org/10.1021/acs.biochem.5b01094
- S003: Rendon and Pardo, "Time-Dependent Kinetic Complexities in Enzyme
  Assays" (2025), https://pmc.ncbi.nlm.nih.gov/articles/PMC12108978/
