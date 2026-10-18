# Vectorization provider pilot result

Date: 2026-10-07.

The frozen vectorization design passed its mechanical gate with one complete
24-repeat permutation block, four arms, three adaptive rounds, and 288 planned
proposal slots. The freeze hash is
`sha256:a25fbb9ca947a6e387d28b7b3d8d7b52b634f0b06f19683dca989967e2a4c553`.

A resume run then opened the public endpoint and completed the shared baseline
for all 24 repeats. The previous attempt also completed eleven arm-round
records across the first three repeats, including real model proposals and
public scores. A fresh run with `--ignore-user-config` failed on its first
proposal with repeated `401 Unauthorized` responses from
`wss://api.openai.com/v1/responses`; this is a provider-authentication failure,
not a task or evaluator failure. The raw partial artifacts are retained at
`/tmp/egab-vector-run-20261007` and
`/tmp/egab-vector-run-ignore-config-20261007` in the execution environment;
they are not submission artifacts and are not used as endpoint estimates.

This pilot establishes provider and evaluator executability only. It does not
support a treatment contrast, a completed independent scientific endpoint, or a
claim about adaptive priors. A restart requires a valid authenticated endpoint
configuration for the proposal provider. It must resume only from a newly
audited frozen root or an explicitly recorded continuation with the same plan
hash.
