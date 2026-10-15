# Westlake streaming execution result

Date: 2026-10-07. This record supersedes a global "Westlake unavailable"
diagnosis: the existing environment credential works at
`http://47.114.62.223/v1`. Credentials are not archived.

## Delivery failures retained

- `artifacts/vectorization-westlake-deepseek-infra-20261007`: the initial
  non-streaming 8192-token response had empty content and exhausted its
  generation budget on reasoning; the next request disconnected.
- `artifacts/vectorization-westlake-glm-infra-20261007`: six requests were
  archived, five empty length-limited provider responses were recorded, and
  one request remained unresolved when the operator stopped the pilot.
- `artifacts/vectorization-westlake-deepseek-delivery32k-20261007`: the first
  non-streaming 32768-token request disconnected after about 120 seconds.

These partial pilots remain separate. They neither estimate material effects
nor establish a particular gateway timeout mechanism.

## Completed calibration

The task-neutral streaming canary passed complete-schema JSON, finish marker,
and DONE checks. The subsequent one-repeat, four-arm calibration at
`artifacts/vectorization-westlake-stream32k-20261007` completed all four
proposals. Every response reported `deepseek-flash`, HTTP 200,
`finish_reason=stop`, and strict valid JSON. All four candidates passed public
correctness and were kept. The archived public scores were:

| Arm | Public score |
| --- | ---: |
| NATIVE | 68.80173790037385 |
| EVIDENCE_PROSE | 42.09937042082397 |
| STATIC_CARDS | 63.937096976990645 |
| ADAPTIVE_PRIOR | 62.78244712689545 |

These single public observations are delivery diagnostics, not an arm ranking
or prior efficacy estimate. The native response used 16433 completion tokens,
including 15002 reasoning tokens. Its delivery illustrates why an 8192-token
empty response cannot by itself establish a material failure.

The existing scorer's search audit verified all 130 archived artifacts,
completion counts, run-summary hashes, and final candidate hashes, without
opening the hidden endpoint:

- Freeze: `sha256:512da8bbebb08451d307f1ff7b1439c38dcf7c5e874c282e772bb3150cf633b4`.
- Completion: `sha256:f1e232c86118eea51a2c6b76c4326b7350d0e8c35d8524a55d200db06cb0226e`.
- Manifest: `sha256:2daebfc16222e59317df5d73fd48371750525a3000b0164512ca1d1bb18e01b3`.

## Separate replication

The already frozen replication was launched at 2026-10-07 05:29:36 UTC:

- Search root: `artifacts/vectorization-westlake-stream-full-20261007`.
- Freeze: `sha256:60df8037fdfa688b30823db180515882dcc48412cf48b7f205f291d46c0487a2`.
- Planned denominator: 24 repeats, four arms, three rounds, 288 proposals.
- Complete arm-order permutation block; identical model and provider settings
  to calibration. No content repair, retries, or output expansion.
- Primary contrast: ADAPTIVE_PRIOR - STATIC_CARDS. Practical improvement and
  harm thresholds 0.05; alpha 0.05; minimum valid blocks 24; 10000 bootstrap
  samples, as fixed by the streaming protocol before replication.

`launch_record.json`, `execution.log`, and `process_exit.json` identify the
durable execution and its eventual exit. A separate follow-up at
`artifacts/vectorization-westlake-stream-followup-20261007` waits for a
successful process exit and verifies the search and materialization hashes
before binding the analysis contract and invoking the existing sealed scorer.
Its output root is `artifacts/vectorization-westlake-stream-endpoint-20261007`.
It refuses incomplete searches, changed freezes, and repeated openings.

At this record's creation, replication was running and its hidden endpoint
was unopened. Completion and endpoint efficacy require their authoritative
markers; this document does not imply either. Calibration is never pooled
with replication. Even completed replication measures repeated generation
on one numerical-kernel task, not 24 independent scientific tasks or broad
EGAB effectiveness.
