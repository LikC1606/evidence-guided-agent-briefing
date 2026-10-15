# Vectorization Endpoint Results

## Provenance status in this checkout

This file records the frozen result and its expected artifact bindings. The
ignored artifact root named below is not present in the current checkout, so
the four hashes cannot currently be rechecked here. Until that release bundle
is restored and audited, treat this document as a result record rather than a
reproducibility witness; it is not included in the manuscript's verified
evidence set.

## Run Identity

The four-arm public search completed 288 proposals and 96 arm summaries before
endpoint access. The sealed scorer then evaluated one final candidate per arm
for each of 24 balanced repeats. All 96 endpoint observations were valid and
there were no exclusions.

The released ignored artifact root is:

```text
artifacts/vectorization-endpoint-confirmatory-v1-20260810/
```

Its analysis binds:

- search completion hash: `sha256:7fb1b717da45530e2cb9a11f8ca366e5c62c73dc37f30fb6f0a5465e2d80c53e`;
- freeze hash: `sha256:55b04c68e0b9a3c87f5d9908e83348f50d91ee2173e5b8c3967c22a290b69dae`;
- materialization manifest hash: `sha256:91a5c31dc7e5bffba2d2d318e6e55bd462cf8379ad92feb083edeec964413a6a`;
- analysis contract hash: `sha256:66049a7df43a1563dba20e62d5faa4e3652e99e2138ca62af46640de8d15a21e`.

## Primary Contrast

The endpoint is correctness-gated geometric mean of per-case median runtime,
where lower is better. The primary contrast is:

```text
ADAPTIVE_PRIOR - STATIC_CARDS
```

Across 24 matched repeats:

| Statistic | Result |
|---|---:|
| Valid blocks | 24/24 |
| Adaptive faster | 10 |
| Ties | 0 |
| Static faster | 14 |
| Mean relative delta | -0.936% |
| Median relative delta | +1.783% |
| Bootstrap 95% CI for mean relative delta | [-8.664%, +6.419%] |
| Exact paired sign-test p-value | 0.541 |

The frozen decision is `NO_CLEAR_ENDPOINT_EFFECT`. The mean is slightly
negative, but the paired signs favor static cards, the interval includes both
meaningful improvement and harm, and the test does not reject no difference.

## Secondary Contrasts

| Contrast | Mean relative delta | Median | 95% CI | Sign-test p |
|---|---:|---:|---:|---:|
| `STATIC_CARDS - EVIDENCE_PROSE` | -2.992% | -3.318% | [-8.994%, +3.543%] | 0.307 |
| `EVIDENCE_PROSE - NATIVE` | +4.563% | -0.279% | [-4.437%, +13.945%] | 0.839 |
| `ADAPTIVE_PRIOR - NATIVE` | -2.038% | -4.280% | [-11.870%, +8.297%] | 0.541 |

These are descriptive matched contrasts on one hardened numerical-kernel task.
They do not support a general scientific-agent efficacy claim.

## Interpretation

The endpoint result is negative for the strong claim of an adaptive runtime
speedup. It does not show that the Skill is harmful: all endpoint candidates
passed correctness, and the public search plus endpoint evaluation measure
different surfaces. It does show that the current vectorization task does not
provide evidence for a reliable endpoint advantage of Adaptive Prior over
Static Cards.

The correct paper statement is therefore:

> On one MLAgentBench-derived vectorization task, the four-arm infrastructure
> and sealed endpoint evaluation were successfully executed, but Adaptive Prior
> did not produce a statistically or practically clear runtime improvement over
> Static Cards.

Do not tune the current cards and rerun this same endpoint as confirmation. The
next experiment must be a fresh, multi-task study that preserves the frozen
negative result and tests whether any process benefit transfers to independent
scientific-agent tasks.
