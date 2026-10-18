# Real scientific task screen: explicit non-thinking request

2026-10-06, v0.1. New development cohort; do not overwrite the default-mode
screen or call its missing programs scientific errors.

## Why a new service setting

The default-mode screen stopped at its registered delivery gate: both initial
responses exhausted 8192 completion tokens, reported 8192 reasoning tokens and
emitted no content. Its six revision branches were not run. Preserve its
manifests, starts, responses, analysis and completion audit unchanged.

First record one task-neutral interface canary at the same WestlakeHPC endpoint
and GLM-Flash alias, with `thinking: {type: disabled}`, temperature 0.6 and
max_tokens 512. Request only `def square(x): return x*x`. One attempt; retain
payload, response and usage. Proceed only if a stop-terminated response supplies
executable code that returns 9 and 16 for -3 and 4, reports zero reasoning
tokens, and has no nonempty reasoning field. This is an observed interface
check, not a guarantee that difficult tasks will deliver or that the gateway
implements an immutable vendor mode. If it fails, stop and report it.

## Scientific calls

After the canary, freeze two initial payloads with the same explicit thinking
parameter and the original 8192-token ceiling. Reuse the identical sanitized
structure data, index split, task text, annotation-derived B/M materials and
successful local reference preflight from the default-mode screen. Record
matching hashes; no repeated reference fit or new data selection is needed.

All semantic, resource, extraction, public-feedback, matched-branch and scoring
rules remain those of `docs/prior-real-science-screen-protocol.md`. The new
setting is common to all initial and revision calls. Maximum 9 requests total:
one canary plus two initial and six revisions. Retain the same delivery gate:
if neither initial program executes, stop without running the six branches.
No retries, expansion, hidden-score rescues, or task replacement.

Initial candidates are new generations, not repairs or reclassifications of
the old length failures. The change was chosen after observing old delivery,
so no causal comparison of the two service settings is claimed. Prior effects
are assessed only within this new common setting and shared initial states.
One task and two unseeded draws remain development evidence.

Artifacts: paper/analysis/results/prior_real_science_nonthinking_raw/.
Runner: paper/analysis/run_prior_real_science_nonthinking.py, using the frozen
semantic runner without editing it.
