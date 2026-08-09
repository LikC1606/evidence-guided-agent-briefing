# Hardened Yelp Autoresearch Pilot v2

## Status and Claim Boundary

This is an automatically screened, CPU-only infrastructure and efficacy pilot
on one hardened Yelp Review Full derivative. It is not an official Yelp score,
a multi-task confirmatory experiment, or evidence that structured priors are
generally beneficial. Human review was waived; the prior is explicitly
`proxy_reviewed`.

## Benchmark Selection

The frozen mechanical screen selected `yelp-review-full-hardened-v2` because:

- the pinned dataset snapshot and required libraries were already local;
- no GPU, network download, paid benchmark API, or pretrained model was needed;
- one editable `train.py` and three feedback rounds fit the autoresearch loop;
- calibration feedback and the final endpoint could be isolated from the agent;
- task-relevant sources supported falsifiable text-classification priors.

The official nanochat autoresearch task was not selected because it requires a
visible NVIDIA GPU and this environment exposed none. Existing local benchmark
families with prior EGAB outcomes were not reused for a nominally fresh pilot.
The complete decision record is
`assets/confirmatory_tasks/yelp-review-full/prior_v1/benchmark_selection.json`.

## Leakage Restart

The first hardened adaptation was invalidated before endpoint scoring. Its
agent-visible calibration rows contained labels, and a legal candidate copied
them into one-hot predictions, producing public accuracy `1.0`. The hidden v1
endpoint was never opened. All v1 artifacts are retained under
`artifacts/yelp-autoresearch-invalid-label-leak-v1-20260810` and excluded.

Version 2 exposes only `case_id,text` in calibration and evaluation rows.
Calibration labels and the public scorer are harness-only; final labels remain
verifier-only. Fresh rank offsets (`train=17500`, `test=10000`) make all v2
partitions disjoint from v1.

## Frozen Design

| Item | Value |
|---|---|
| Arms | `NATIVE`, `FREE_TEXT`, `STRUCTURED_PRIOR` |
| Primary comparison | `STRUCTURED_PRIOR - FREE_TEXT` |
| Search size | 3 repeats x 3 arms x 3 rounds = 27 proposals |
| Model | `gpt-5.6-sol`, reasoning effort `medium` |
| Candidate budget | 180 seconds, four pinned CPU threads |
| Keep rule | public accuracy must strictly increase |
| Candidate isolation | no network interfaces; isolated PID/mount namespaces; host `/workspace` hidden |
| Tool exposure | Codex tools disabled for proposal generation |
| Human gate | waived; prior remains `proxy_reviewed` |

The search plan was frozen before scoring with hash
`sha256:3867603fd7ea61a0ec649275118232c65ccc6ad30cd6fd1d19a0ca12bd5070ac`.
All nine arms and 27 proposals completed before the separate scorer opened the
hidden endpoint. Twelve candidates were retained. Two candidate executions were
invalid and discarded but kept in cost accounting; there were no proposal
schema failures, timeouts, protected-file mutations, or candidate tool calls.

## Endpoint Results

| Repeat | `NATIVE` | `FREE_TEXT` | `STRUCTURED_PRIOR` | Structured - prose |
|---:|---:|---:|---:|---:|
| 1 | 0.5430 | 0.5524 | 0.5472 | -0.0052 |
| 2 | 0.5532 | 0.5514 | 0.5450 | -0.0064 |
| 3 | 0.5454 | 0.5444 | 0.5544 | +0.0100 |

Primary descriptive summary:

- mean structured-minus-prose accuracy: `-0.000533`;
- median: `-0.0052`;
- sample standard deviation: `0.009142`;
- wins/ties/losses: `1/0/2`.

Secondary mean deltas were `+0.001667` for structured versus native and
`+0.002200` for prose versus native.

## Interpretation

The result is mixed and does not support the hypothesis that structured prior
cards outperform evidence-equivalent prose on this task. It does show that the
three-arm autoresearch path, feedback isolation, delayed endpoint opening, and
hash audit can run end to end without a human gate. Three repeated searches on
one task are not three independent benchmark tasks, so no significance or
cross-task generalization claim is made.

## Provenance

- endpoint payload result hash:
  `sha256:515f8d48d5a80261cb502b1d684054d93467f007d960a25a346d204ef697f4a3`;
- endpoint summary file hash:
  `sha256:9e8a93b41e06f8b28da8ed6b3bea31db8f84bab3d8e54955d2b8f10976b24454`;
- scorer hash at scoring:
  `sha256:d517a883556d1b813b5d896551aa3764adf04f1e979444ca501db747f1c0af4b`;
- post-endpoint integrity audit: all nine reports, paired aggregation, result
  payload, completion marker, and zero-row exclusion audit passed.

Raw local outputs are under `artifacts/yelp-autoresearch-pilot-v2`. Reproduce
the integrity audit with:

```bash
egab prior-yelp-autoresearch-score \
  --search-root artifacts/yelp-autoresearch-pilot-v2 \
  --verify-existing \
  --scorer-at-scoring-sha256 \
  sha256:d517a883556d1b813b5d896551aa3764adf04f1e979444ca501db747f1c0af4b
```
