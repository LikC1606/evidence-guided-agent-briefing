# Fresh GNW AutoResearch Replication V1

## Question

Does the sampled-state literature prior reproduce its positive first-round
utility effect in AutoResearch, using the same fresh GeneNetWeaver task and a
fresh framework-specific common-random-number block?

## Frozen Comparison

- Framework: AutoResearch driven through the local Codex executable.
- Model: `gpt-5.6-terra`, medium reasoning effort.
- Arms: `UNIFORM_PRIOR` and `LITERATURE_PRIOR`.
- Proposal space: open, with no controller candidate list or reranking.
- Intervention: one controller-private prior-predictive state sampled at task
  start; no online prior update.
- Budget: one round and no agent-visible public evaluation calls.
- Evaluation: unchanged public case and AUPRC evaluator from sampled-state V2.
- Retries: none. A failed counted cell remains failed.
- Hidden evaluation: disabled.

The source V2 task seed and arm trees must still match their frozen hashes
before they can be copied. The source contract and audit erratum are copied into
the replication root as provenance.

## Sample

The controller scans AutoResearch replicate IDs independently of V2 outcomes
and retains the earliest draws satisfying the unchanged causal-stratum quotas:

| Stratum | Replicates | Count |
|---|---|---:|
| Shared true | `1`, `2`, `3` | 3 |
| Literature-only true | `4`, `6` | 2 |
| Shared false | `24` | 1 |

Each replicate is paired across arms with a shared draw. Arm order alternates
within the six pairs.

## Endpoint And Gate

The primary endpoint is the natural-stratum weighted paired round-1 system
utility AUPRC difference, Literature minus Uniform:

`sum_h p(h) * mean_pair_delta(h)`

The replication gate passes only when all four frozen checks pass:

1. The weighted utility difference is strictly positive.
2. The Literature-only-true difference is strictly positive.
3. Literature has no more invalid or failed cells than Uniform.
4. Every startup-state, trace, and public-execution audit passes.

Trace validation uses the original predictive prior as its prior contract. The
sampled-state card is used only to audit the sampled state and construct the
state-conditioned evidence packet. This distinction is frozen before outcomes.

Passing this public replication permits design and freezing of a separate
hidden protocol. It does not itself authorize hidden evaluation or a formal
significance claim.
