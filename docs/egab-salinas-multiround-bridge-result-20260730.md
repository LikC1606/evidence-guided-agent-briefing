# EGAB Salinas Multi-Round Bridge

## Decision

The prospectively frozen v2 block **failed its final gate**. The
literature-derived startup state improved the two-round accepted-incumbent AUC
over the matched Uniform prior in both frameworks, but it did not improve over
Native in AutoResearch.

| Framework | Literature - Uniform AUC | Literature - Native AUC | Gate |
|---|---:|---:|---|
| DeepScientist | +0.008893 | +0.007610 | passed |
| AutoResearch | +0.011082 | -0.004317 | failed |

Across the four framework-replicate pairs, Literature beat Uniform in `3/4`
pairs and beat Native in `3/4` pairs. Literature reached the frozen target one
round earlier than Uniform in `3/4` pairs. These counts are descriptive; with
two replicates per framework, no significance claim is allowed.

The primary quantity is the mean of the accepted incumbent after rounds 1 and
2. It should be called **accepted-incumbent AUC**, because the frozen controller
requires a `+0.01` public improvement before promoting a valid candidate. A raw
candidate-AUC sensitivity check gives the same interpretation: mean Literature
minus Uniform is `+0.010125`, while mean Literature minus Native is only
`+0.000840`.

## Mechanism Audit

- Literature exposed the true spatial-context state in round 1 and no prior in
  round 2 in all four treatment cells.
- Uniform exposed the discordant false state in round 1 and no prior in round 2
  in all four matched controls.
- Native and Literature independently proposed a local spatial-context
  mechanism in all `4/4` first-round cells. Uniform proposed a non-spatial route
  in all `4/4` first-round cells.
- The prior therefore changed open hypothesis generation as intended, but the
  useful Salinas route was already obvious enough for Native to discover.

This explains the result: EGAB has a clear advantage over the matched Uniform
state, but the supplied knowledge is not conditionally novel relative to the
native agent. The experiment supports direct startup-state conditioning, not a
claim that EGAB reliably beats unconstrained native search.

## Validity Boundary

- The task was selected after positive one-round Salinas evidence, so this is a
  mechanism-to-trajectory bridge, not new-task generalization.
- The block used public evaluation only. No hidden evaluation was opened.
- All `12/12` cells and `24/24` rounds completed with one-shot startup timing
  audits passing. The run used 48 model invocations and 4,951,225 recorded
  model tokens.
- The v1 attempt is retained as an infrastructure failure. It stopped after a
  shared user-site NumPy installation became transiently incomplete and is not
  efficacy evidence.
- v2 isolated the shared user site and exactly reproduced the frozen starter
  metric twice before model execution.

The durable v2 artifacts are under
`D:/My work/egab_runs/hyperspectral_salinas_multiround_bridge_v2_20260730`.

## Paper Use

Use this block as bounded evidence that a literature-derived sampled startup
state can alter the first open hypothesis and improve early accepted-incumbent
search relative to a matched uninformative prior. Do not present it as
cross-framework superiority over Native, general multi-round efficiency, or a
confirmatory independent-task result.
