# Streaming transport calibration and same-task replication

The non-streaming 32768-token pilot failed on its first request with a remote
disconnect at about 120 seconds despite a 480-second client timeout. Its
plan, request, provider record, and terminal infrastructure failure remain
unchanged. This suggests a transport boundary, not a scientific outcome or
proof of a particular gateway timeout mechanism.

First run one task-neutral schema canary using `deepseek-flash`, temperature
0.6, max_tokens 1024, timeout 60, stream=true, and include_usage=true at
`http://47.114.62.223/v1`. Request the complete proposal schema with a trivial
function. The check requires strict complete JSON, finish_reason=stop, and
the SSE DONE marker. It does not execute the function or inspect endpoint data.
Raw SSE and the reconstructed response are archived with request hashes;
missing usage remains unknown rather than zero. Parse SSE with pinned
`sseclient-py==1.8.0`, not a task-specific string repair.

Only if that interface check passes, freeze a fresh four-proposal calibration:
one repeat, four arms, one proposal per arm, identical unchanged material and
task inputs, `deepseek-flash`, temperature 0.6, max_tokens 32768, timeout 480,
stream=true, include_usage=true, one HTTP attempt, no retry, no JSON repair,
and no output expansion. Raw SSE is capped at 64MB; reconstructed response
at 2MB. A stream without both DONE and a finish marker is incomplete transport.
Every invalid generated proposal consumes its slot; transport errors fail-stop.
No sealed endpoint is opened in this calibration.

If the public reference executes and at least one schema-valid proposal is
delivered, freeze a separate 24-repeat, four-arm, three-round replication
(288 proposals) with the same provider settings. Admission never depends on
the sign or magnitude of public speedup or an arm winning. Every matched
request, rejected candidate, fallback incumbent, and final endpoint belongs
to the planned denominator. Primary contrast is
`ADAPTIVE_PRIOR - STATIC_CARDS`; practical improvement and harm thresholds
0.05, alpha 0.05, minimum valid matched blocks 24, bootstrap samples 10000.
Bind immutable completion/materialization hashes after search completion and
open the sealed endpoint only in the separate scorer. Retain raw HTTP/SSE,
usage, actual model IDs, public observations, and full candidate hashes.

All prior/task/public-checker rules remain those of the existing vectorization
contract. No failed pilot is resumed with these new parameters, and pilots are
not pooled with replication. This is one hardened numerical-kernel task with
uncontrolled generation seeds, not independent scientific-task confirmation
or a universal EGAB efficacy claim.
