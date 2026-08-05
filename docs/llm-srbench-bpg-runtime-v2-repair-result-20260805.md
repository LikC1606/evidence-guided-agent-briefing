# LLM-SRBench BPG Runtime V2 Repair

Date: 2026-08-05

## Decision

The `bio_pop_growth` benchmark family remains suitable for EGAB. The repaired
DeepScientist runtime is stable enough to freeze a new formal protocol, but the
old confirmatory campaign must not be resumed as if its controller were
unchanged.

## Failure and Repair

All three BPG20 arms completed their numerical analysis but failed a verbose
nine-field helper API. The failure was infrastructure, not an owner-evaluated
scientific result.

Runtime v2 makes four bounded changes:

1. `emit_method_candidate(source, candidate, reference, outcome)` is the normal
   API; natural metric aliases remain accepted.
2. Hypothesis metadata and mounted property IDs are derived from controller
   artifacts instead of being duplicated in the helper call.
3. The agent submits the public-validation winner between its open-space
   hypothesis and its self-generated falsification reference. It does not
   search a third route. This prevents a rejected prior mechanism from being
   submitted merely because the prior proposed it.
4. Source binding accepts exact bytes or a restricted normalized-AST
   equivalence that removes docstrings and normalizes signed multiplication.
   Coefficient, variable, operator, or control-flow changes still fail.

## Development Gates

The first BPG15 two-round gate completed all six agent and owner rounds. It
verified basic two-round stability but preceded the development binding
requirement. Official OOD NMSE after round 1 was:

| Arm | BPG15 OOD NMSE |
|---|---:|
| Native | 2116.165790 |
| Evidence only | 0.00352273 |
| Literature prior | 0.0575974 |

Literature Prior strongly beat Native but not Evidence Only in this draw.

The final BPG13 gate used runtime v2 in all six rounds. Every round had a valid
v2 analysis receipt, zero tool failures, a valid method binding, and a valid
owner evaluation. Five bindings were normalized-AST equivalent and one was an
exact byte match.

| Arm | Round 1 official OOD NMSE | Round 2 final OOD NMSE |
|---|---:|---:|
| Native | 0.139632 | 0.000004543 |
| Evidence only | 0.0554903 | 0.139632 |
| Literature prior | 0.139632 | 0.000004543 |

BPG13 shows heterogeneous prior value rather than a guaranteed treatment win:
the prior rejected its first proposed extra mechanism and safely fell back,
then supported a cubic extension in round 2. This is useful mechanism evidence
but not a positive primary-effect result.

## Verification

- Focused runtime and trial tests: `92 passed`.
- Full repository suite: `2148 passed, 2 skipped, 6 failed`.
- Two failures are legacy BLADE fixtures that expose treatment metadata in an
  anonymous Lite contract.
- Four failures share one pre-existing release-safety scan finding in unrelated
  QSAR/UCR files.
- No experiment or agent process remained active after the gates.

## Formal Status

BPG5, BPG23, and BPG20 remain intention-to-treat protocol-debug records. They
must not be silently discarded. Because runtime and decision rules changed
after those blocks, the remaining tasks cannot be appended to the original
campaign under its old freeze. A new v2 protocol and untouched-task split are
required before further paper-counted execution.
