# GLM vectorization provider pilot and same-task replication

This contract uses the unchanged public task, four material arms, isolated
checker, and three-candidate keep rule in
`docs/vectorization-autoresearch-preregistration.md`. It is a locally frozen
execution contract, not an externally registered scientific experiment.

The first Westlake pilot, `vectorization-westlake-deepseek-infra-20261007`,
terminated after one 8192-token DeepSeek response (length finish, empty content)
and a remote disconnect on the next arm. Its 12 planned slots were not
completed, the endpoint remained sealed, and no treatment contrast is available.
The adapter now archives remote disconnects under the same transport-failure
classification. The original root and plan hash remain unchanged; it is not
resumed under a modified adapter or model. Do not infer that every DeepSeek
request is undeliverable from that single length-terminated response.

The new pilot freezes `glm-flash` at `http://47.114.62.223/v1`, temperature 0.6,
8192 output tokens, 180-second timeout, one HTTP attempt per proposal attempt,
one harness attempt, and no content retry, output expansion, or JSON repair.
It has one repeat, four arms, three rounds (12 planned proposals), incomplete
arm-order balance, and no sealed endpoint. It establishes execution and
delivery feasibility only; its public scores are not treatment estimates.

If this pilot completes, a separate fresh root may freeze the same settings
for 24 repeats, all arm permutations, and 288 planned proposals. The primary
contrast is sealed-runtime `ADAPTIVE_PRIOR - STATIC_CARDS`; practical relative
improvement and harm thresholds are 0.05, alpha 0.05, minimum valid matched
blocks 24, and bootstrap samples 10000. These parameters are fixed here before
any endpoint is opened. After public-search completion, bind its completion and
materialization hashes into the scorer's analysis contract without changing
those values. Never pool pilot and replication, change source materials after
observing results, or call repeats independent scientific task families.

All request payloads, raw responses, actual model IDs, usage, static source
checks, public timing outputs, state changes, final candidate hashes, and the
search completion manifest are retained. Auth credentials stay only in the
environment. Provider transport errors fail-stop without search completion;
invalid generated content consumes its candidate slot. Immutable service
versions and sampling-seed control remain unavailable.
