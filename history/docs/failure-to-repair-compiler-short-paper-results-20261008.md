# Failure-conditioned repair compiler: current results

## Result status

This document is a compact results section assembled from frozen EGAB artifacts.
It reports retrospective and developmental evidence; it does not claim a
prospective treatment effect or a validated compiler transfer result.

## Evidence construction

We represented a repair as an operator with five required parts: an observable
failure signature, an applicability gate, a minimal legal edit, an independent
acceptance contract, and a fallback or abstention rule. A zero-call audit
converted five existing evidence families into a machine-readable ledger. The
audit used the original artifact hashes and performed no model calls or
candidate execution.

## Findings

The strongest local positive result is a backend-specific Stokes repair. Four
saved programs exhibited the same signature: PETSc KSP reason `-11` and zero
finite entries in the solved vector. Setting
`pc_factor_mat_solver_type="mumps"` was a one-field intervention. All four
then produced positive KSP reason `4`, finite solved vectors and finite
evaluations, with stored relative L2 error `1.29e-6` and boundary RMSE
`1.51e-6`. This is a retrospective within-program intervention, so it
establishes reachable repair headroom rather than model-prior efficacy.

The same trace exposes why output-only evaluation is unsafe. Four finite
deliveries were independently marked as failed solves, including fields with
apparently perfect reference error. Their numerical failure was concealed by
analytic or zero-valued postprocessing. Thus `shape`, `finite`, and even a
reference-field score are insufficient acceptance contracts when solver
provenance is observable.

The cross-task contract records provide a complementary negative result. Three
failures were caused by delivery mismatches: one list/dictionary misuse and two
omitted required output fields. Adding a generic action/check description did
not guarantee interface completeness. A repair operator therefore needs an
explicit input/output contract, not only a plausible edit or diagnosis.

The fixed-budget Stokes component comparison also favors executable action over
unresolved diagnosis in this narrow setting. The action arm validated `6/6`
proposals; the diagnosis-only arm validated `0/6`, with all six requests
terminating at the output limit. Because the arms differ in output length and
were run on one task, this is operational evidence, not a clean information
ablation.

Finally, the six-task preserve-valid pilot shows delivery-or-correctness regressions. In the
matched-actionable arm, round-one repair recovered `0/12` initially incorrect
cases and regressed `7/12` initially correct cases. The result motivates an
explicit `preserve-if-valid` operator and a harmful-edit endpoint. It also
prevents interpreting a more actionable prior as universally beneficial.

## What the evidence supports

The prospective mismatch probe now has complete accounting for its 36 frozen
cells: 25 returned model responses, 10 recorded HTTP 502/503 failures, and one
interrupted request remained transport-unknown. Strict validated deliveries
were N 7/12, RAW 9/12, and COMPILED 4/12. All five response-format failures
were recovered by post-hoc extraction of a single code block, with no program
edits; all 25 returned programs then passed the local numerical verifier.
In particular, N recovered all five matched failures with available responses,
and RAW preserved validity in all five observed mismatched states. No harmful
executable edit was observed.

Among three RAW/COMPILED mismatch pairs with both responses, post-hoc
extraction gave identical 3/3 task validity, while AST preservation was 1/3
versus 3/3. The observed difference concerns instructed code preservation,
without a numerical or harm-prevention gain. Provider censoring is unequal
(N 2, RAW 3, COMPILED 6), and these selected comparisons are not causal
estimates. The mechanically satisfied AST-preservation continuation criterion
does not justify expanding the compiler claim. Stop expansion of these simple
micro-tasks; retain them as a measurement-boundary result. See
`failure-to-repair-compiler-mismatch-results-20261008.md` for full accounting.

Across these artifacts, prior value is associated with four properties:

1. the signature is grounded in an independently observable failure;
2. the edit is minimal and legal in the current environment;
3. acceptance checks the computation before postprocessing and covers the
   delivery schema;
4. mismatch and already-valid states trigger fallback or abstention.

The evidence does not support a claim that longer background knowledge,
descriptive diagnosis, or a specific backend prior generally improves agents.
The completed micro-task probe does not establish a general compiler advantage.
The useful next unit is a demonstrated information deficit about the admitted
runtime, with computation provenance as acceptance. The existing Stokes
backend intervention supplies local evidence of that deficit; its action
success remains a single-task, fixed-budget result with delivery confounding.

Machine-readable outputs are in
`artifacts/failure-to-repair-compiler-audit-20261008/analysis.json` and
`repair_operator_ledger.json`.
