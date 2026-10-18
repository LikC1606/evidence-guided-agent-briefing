# Vectorization Autoresearch Infrastructure Pilots

## Scope

Four one-repeat, two-round, four-arm infrastructure pilots were attempted on
2026-08-10. All used `gpt-5.6-sol` with `medium` reasoning effort and the frozen
public-only vectorization search. None opened the endpoint. None is eligible
for a treatment-effect or efficacy analysis.

## Pilot v1: Failure Accounting Discovery

The frozen plan requested eight proposals. Every Codex invocation exhausted
its internal reconnect sequence and returned HTTP 502 before emitting a
proposal. The v1 runner normalized those transport failures as invalid
candidate observations and finalized all arms. No candidate code was executed,
but treating provider outages as agent failures would confound infrastructure
availability with treatment behavior. The entire run is excluded.

Local audit record:
`artifacts/vectorization-autoresearch-infra-pilot-v1-20260810/pilot_exclusion.json`.
It binds the original plan, completion marker, and artifact manifest. The
completion marker demonstrates only that the old failure-accounting contract
ran to completion; it is not evidence that a model completed the task.

## Contract Correction

Provider transport failures now use a frozen proposal-level retry count and
delay. If all attempts fail, the runner writes an infrastructure-failure
record, leaves public state and budget unchanged, creates no action or public
observation, and exits without `search_complete.json`. Invalid model content
remains an agent failure and still consumes budget; provider unavailability
does not.

This distinction is covered by
`test_vectorization_provider_failure_does_not_consume_public_budget`.

## Pilot v2: Fail-Stop Verification

The v2 plan froze three attempts with a five-second delay for each proposal.
The first `NATIVE` proposal received three HTTP 502 failures after approximately
79, 84, and 69 seconds. The runner then fail-stopped as designed:

- completed model proposals: 0;
- public candidates executed: 0;
- public state round: 0;
- public budget consumed: 0 of 3;
- action records created: 0;
- completion marker created: no;
- endpoint opened: no.

Local audit record:
`artifacts/vectorization-autoresearch-infra-pilot-v2-20260810/pilot_exclusion.json`.
It binds the plan, retry ledger, and infrastructure-failure artifact.

## Pilot v3: Provider-Schema Compatibility Discovery

After three authenticated non-CLI probes returned HTTP 200, v3 started from a
fresh frozen root. Its first `NATIVE` proposal exhausted all three frozen
attempts with HTTP 502. It again consumed no public budget and did not create a
completion marker or open the endpoint.

Parameter-level probes then isolated the failure to the `uniqueItems` JSON
Schema keyword: the full proposal schema returned HTTP 502, while an otherwise
identical schema with only `uniqueItems` omitted completed successfully through
the same Codex CLI. The canonical schema and local validator retain uniqueness
as an acceptance requirement. The provider receives a deterministic transport
projection, whose hash and omitted-keyword list are frozen in subsequent plans.

## Pilot v4: Successful End-to-End Verification

The corrected provider path completed all eight proposals, public candidate
checks, state updates, arm finalizations, manifest generation, and completion
audit. Every round produced a schema-valid proposal and correctness-valid
public observation. The run generated `search_complete.json` with four complete
arms and eight complete proposals while keeping the endpoint sealed.

V4 establishes infrastructure readiness only. Its single incomplete
arm-permutation block cannot estimate a treatment effect and is not pooled with
confirmation.

## Confirmatory Public Search Status

The subsequent complete search froze one balanced 24-permutation block with 24
repeats, four arms, and three proposals per arm. It completed all 288 proposals
and all 96 arm summaries. The completion marker records freeze hash
`sha256:55b04c68e0b9a3c87f5d9908e83348f50d91ee2173e5b8c3967c22a290b69dae`
and artifact-manifest hash
`sha256:fc72a77f54038091509f670ee7fc6cfb9f65b9ef454c208e747f203fe82d0dc1`.
The endpoint was then opened only through the separate scorer after the audit
passed. All 96 endpoint observations were valid with zero exclusions. The
primary `ADAPTIVE_PRIOR - STATIC_CARDS` result was a descriptive null:
mean relative delta `-0.936%`, median `+1.783%`, bootstrap 95% CI
`[-8.664%, +6.419%]`, and exact sign-test `p=0.541`. The endpoint output is
not a broad efficacy result.

## Sealed Endpoint Audit Status

The post-search scorer audited all 6,049 manifest entries, 96 final arm
candidates, the search completion and plan hashes, and the materialized
verifier evaluator/config/environment hashes without opening the endpoint. The
audit returned `ready=true`; the subsequent explicit `--open` execution
completed all 96 evaluator calls.

Because the numerical practical/harm thresholds were not present in the
original pre-search registration, the tracked contract is disclosed as an
addendum. The endpoint result is limited to a descriptive within-task claim and
cannot be represented as pristine pre-search confirmation.

## Interpretation And Restart Rule

The infrastructure pilots validate isolation and corrected failure accounting,
not adaptive prior efficacy. Do not report eight invalid proposals from v1 as
model failures or as a negative prior effect. Do not pool infrastructure pilots
with the confirmatory treatment analysis.

Start a fresh output root only after an authenticated proposal can complete
through the exact Codex CLI and transport-schema path.
Freeze model, reasoning effort, retry policy, schedule, and runner hash again.
Use an incomplete 24-permutation block only for another infrastructure pilot;
use complete 24-repeat blocks for confirmatory treatment estimates.
