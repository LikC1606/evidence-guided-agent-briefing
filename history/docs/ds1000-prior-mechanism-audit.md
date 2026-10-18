# DS-1000 Prior Mechanism Audit

The aggregate DS-1000 gain is not a single mechanism. The base arm's eight
budget failures mix semantic, task-contract, and output-interface errors. The
audit compares visible prompts, stored candidates and failures, and the actual
v1/v2 brief definitions. It does not infer latent model knowledge from failure
alone. The row-level audit is in
`paper/analysis/results/ds1000_base_failure_mechanisms.csv`.

## What the cases show

Task 772 (Scipy) already uses `scipy.integrate.quad` in all three base attempts;
the retained error is the absolute z-score, which breaks signed CDF semantics.
Neither brief names `quad` or supplies the signed-CDF correction. Therefore the
gain cannot establish that the material supplied missing API knowledge. Later
successes without feedback are independent resamples; successes with feedback
can additionally involve correction. These channels must remain separate.

Task 404 is labeled **Numpy** in the benchmark although its output is a Pandas
frame. The prompt already shows `int32,float32`; the base casts the first column
but leaves the other columns as float64. Numpy dtype guidance can remind the
Agent of an existing requirement. This is evidence compatible with an attention
or implementation benefit, not proof of a newly supplied dtype fact.

Task 977 is the negative control for naive interpretation. The base candidate
already contains `argmax` and the requested n-by-1 reshape, but the first stored
line has no function-body indentation. Both v2 arms pass; none of the six v1
arms does. This cannot be credited to missing argmax knowledge. The extractor
and the comment-first output instruction form an alternative explanation.

Task 421 is another boundary case. The mathematical operation is present, but
the generated function does not accept the scored call signature. The visible
prompt names `smoothclamp` and supplies parameter variables but does not freeze
the function signature. The failure is therefore also an evaluation-contract
ambiguity. A future task must publish its calling interface; a prior constructed
from the hidden scored invocation would be an invalid intervention.

Tasks 328 and 944 ignore requirements already explicit in the prompt: the
short-length example and selection of zero-valued mask entries. Neither brief
supplies those exact branch rules. Task 950 fails on syntax before the base's
numeric conversion is executed. Task 993 already uses softmax in all three base
attempts; passing repairs retain `conf` instead of calling `conf.item()`.
These cases support separating a method gap, an unused visible constraint, an
ambiguous interface, and an extraction defect.

## Revised active-ingredient claim

The cases motivate the following hypothesis, rather than validate it:

> Useful material targets a decision boundary the current Agent fails to apply:
> a missing method, a neglected constraint, or a discriminating public check.

This is narrower than “domain expertise helps.” The prior must identify the
specific failure boundary: API semantics, shape/dtype/edge contract, or output
interface. If the model already has that knowledge but fails to assemble a
legal continuation, adding more domain facts is not the relevant intervention.
In this audit, none of the eight failures establishes a clean missing-method
case. Four candidates demonstrably contain the method or transformation whose
absence was initially assumed: smoothstep (421), quad (772), argmax (977), and
softmax (993). This does not prove that all relevant knowledge was present.

The cases also explain why a final-score comparison cannot identify the active
ingredient. A single endpoint can mix method discovery, contract compliance,
format compliance, and post-failure recovery. Future runs should annotate the
first action against these mechanisms and score public contract checks before
hidden tests.

## Parser confound in two interface cases

The legacy extractor calls `.strip()` on the extracted continuation. A synthetic
valid indented function body becomes invalid after this extraction; adding a
neutral comment before exactly the same body preserves parseability. This
reproduces the mechanical confound without executing any model candidate.

For tasks 950 and 977, all six stored base attempts become syntactically
parseable after adding four spaces to the first line; none parses as stored.
The v2 arms start with comments and all five of their stored attempts parse as
stored. Across eight arms and two tasks, 16 cells are covered. The counts and
source hashes are in `ds1000_interface_parser_audit.csv` and its manifest under
`paper/analysis/results/`; `paper/analysis/audit_ds1000_indentation.py` reproduces
them. Raw model replies were not retained, so the actual original indentation
cannot be reconstructed. Parseability also does not establish hidden-test
success. This is an alternative explanation of the v2 result, not proof that
the extractor caused every original failure or that all failures are repairable.

## Limits

The classification is an outcome-informed diagnostic over eight retained DS-1000
failures. It is not a blinded causal annotation and should not be used to claim
that one prior field caused a repair. The aggregate table and the mechanism
audit should therefore be reported as explanatory evidence, not as a validated
classifier of prior quality.

The corrected CSV also repairs the previous audit's mislabeled library for
task 404, reversed predicate description for task 944, and incorrect claim that
task 993 lacked softmax. Outcomes and raw run records are unchanged.
