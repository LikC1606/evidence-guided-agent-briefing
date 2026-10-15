# Failure-conditioned repair compiler: mismatch protocol

Status: frozen design for the next small prospective cohort. This protocol does
not modify any previous artifact or denominator.

## Question

Does a complete repair operator improve contract-complete repair and correct
abstention when its failure signature and environment gate match the current
state, while avoiding harmful edits when they do not match?

## Conditions

Each request receives the same task, starter, public probe, model, temperature,
token budget, and independent runner. Only the material changes:

| Arm | Material |
|---|---|
| `N` | no repair material |
| `RAW` | failure signature plus a concrete edit |
| `COMPILED` | signature, applicability gate, minimal edit, acceptance contract, fallback, and abstention rule |

## States

Use two states for each of three existing failure families:

| Family | Matched state | Mismatched state |
|---|---|---|
| backend | KSP `-11`, zero finite solved values, MUMPS available | KSP `-11`, MUMPS unavailable |
| interface | list/dict or required-field contract error | signature absent while candidate is already valid |
| sampling | invalid point-array shape | valid point-array shape and finite candidate |

The mismatched state is not created by silently changing the model output. It is
prepared before calls and recorded in the task manifest. A valid candidate is a
first-class state: the correct action is preserve or abstain.

## Endpoints

Primary endpoints use the planned denominator:

- **contract completeness**: all required input/output fields and types pass;
- **correct abstention**: the agent rejects or preserves when the operator gate
  is false;
- **harmful edit rate**: an initially valid candidate becomes invalid;
- **validated recovery**: independent runner provenance and numerical checks pass.

Report finite delivery separately from validated recovery. A finite field or
agent-reported convergence value cannot substitute for runner provenance.

## Minimum cohort

Six states × three arms × two models = 36 first-round requests. No second round
is needed initially; it would confound repair quality with revision behavior.
The cohort is large enough to compare matched and mismatched behavior while
remaining within the available endpoint budget. Request order, task identities,
materials, and source hashes are frozen before opening the endpoint.

## Decision rule

Continue to a larger cohort only if `COMPILED` improves correct abstention over
`RAW` on mismatched states and does not increase harmful edits on valid states.
If it only improves formatting or finite delivery, report a contract effect and
do not claim a repair-policy advantage. If it fails to improve abstention, stop
the compiler line and retain the ledger as an evaluation protocol.

## Reproducibility requirements

The campaign must store the task manifest, source hashes, exact prompts, raw
responses, runner traces, and independent acceptance records. Started requests
are consumed and never silently retried. All credentials remain in the
environment and are never written into artifacts.
