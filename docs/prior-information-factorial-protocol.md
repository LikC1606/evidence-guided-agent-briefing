# Separating convention information from calculation instructions

## Question and scope

The prior 144-request cohort bundled a laboratory codebook with formulas.
Its post-hoc numerical taxonomy found that nine of twelve DeepSeek no-material
candidates calculated one of the two target conventions on all hidden cases,
although only one implemented the requested mapping. The next experiment
asks whether a convention mapping alone is usable, and how formula definitions
change outputs with and without that mapping.

This is an exploratory component experiment on the same six authored families,
not a new independent task cohort or a demonstration of general scientific
reasoning. Familiar convention names may themselves cue formulas; mapping-only
is semantic convention information, not a raw isolated bit.

## Frozen 2x2 design

- Mapping M absent/present crossed with formula definitions F absent/present:
  none (M0F0), mapping_only (M1F0), formulas_only (M0F1), both (M1F1).
- Six families, two opposite codebooks, two models, one generation per cell:
  96 requests. No separate calibration or content-based resampling.
- Mapping text pairs A/B with convention descriptions. Formula text defines
  both conventions in a fixed order independent of codebook; it never maps
  opaque codes to formulas. Both uses the identical mapping and formula blocks
  used separately. Omission is recorded as no supplied mapping/formula block.
- Data, targets, and eight hidden checks reuse the frozen hidden-prior manifest.
  No hidden check or expected output enters a prompt. The example is the first
  original public input, shown without an answer.
- The risk schema is corrected for all four arms to explicitly locate protocol
  at the input's top level; the original frozen study is not changed. All other
  common schema/task text is retained. Formula definitions explicitly include
  centered cluster sums.
- Independent requests, temperature 0.6, maximum 4096 completion tokens, no API
  seed, two transport attempts, one worker. A seed of 20261008 shuffles all cells
  together. Codebook is not given to the model as a condition identifier.
- New sources, parent manifest, prompts, and schedule are frozen before calls.
  Results use a new directory and are not pooled with the parent study.

## Endpoints and contrasts

The primary endpoint is all eight hidden outputs correct. Retain every planned
cell in its arm denominator and report length termination, empty output, and
execution errors separately. The numerical taxonomy also reports inverse
mapping, a single valid target estimand applied to both labels, other numeric
outputs, and invalid candidates. These fingerprints measure emitted behavior
on the checks, not latent knowledge.

Describe M1F0 minus M0F0 (mapping without formulas), M1F1 minus M0F1 (mapping
with formulas), M0F1 minus M0F0 (formulas without mapping), and M1F1 minus M1F0
(formulas when mapping is present). The difference of these mapping contrasts
is a descriptive factorial interaction; no population significance is claimed.
Report all family-codebook cells and families passing both codebooks.

## Falsifiers and limitations

- If mapping_only works under both codebooks, supplied formulas were not
  necessary for those observed successes. This does not prove an absence of
  formula cues or a model-internal reasoning mechanism.
- If both exceeds mapping_only, the supplied calculation definitions have
  incremental endpoint value in this cohort; output-budget availability can
  contribute to the difference and remains visible.
- If formulas_only computes valid estimands but misses mappings, method
  information and task selection information have different observable roles.
- Unresolved none/formulas_only prompts are identical across opposing targets.
  A fixed function cannot pass both; stochastic draws can accidentally pass
  both, so empirical paired success is not an information-theoretic proof.
- Exact block reuse makes the components nested, but lengths are not matched.
  Formula names/order may influence guesses; the opposite codebooks balance
  correctness for any fixed guess but do not remove prompting effects.
- One draw per codebook, reused families, mutable API aliases, and authored
  conventions constrain transfer. The hypotheses are informed by the parent
  results; this is prospective execution of an exploratory follow-up.

## Artifacts

Materials: `paper/analysis/prior_information_factorial_materials.json`.
Runner/analysis: `paper/analysis/run_prior_information_factorial.py`.
Frozen calls: `paper/analysis/results/prior_information_factorial_raw/`.
Summary: `paper/analysis/results/prior_information_factorial_analysis.md`
and `.json`, with candidate/family/arm CSV tables.
