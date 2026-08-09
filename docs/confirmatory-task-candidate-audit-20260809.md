# Outcome-Blind Candidate Audit (2026-08-09)

## Scope

This audit records why a sixth mechanically executable confirmatory task was
added. It is a task-availability decision, not evidence about the relative
performance of `NATIVE`, `FREE_TEXT`, or `STRUCTURED_PRIOR`.

The screening rule was fixed before running any real candidate endpoint:

1. source code or dataset assets must already exist locally;
2. materialization must require no network, paid API, GPU, or hidden historical
   run artifact;
3. the task must have a deterministic, budgetable endpoint with final labels or
   evaluator logic separable from the agent mount;
4. candidate selection and partitioning must not use labels, baseline scores,
   treatment outcomes, or historical optimization reports;
5. source identity, environment, data partition, parser, and claim boundary
   must be hash-bindable.

## Local Evidence

The MLAgentBench checkout exposed several possible tasks. Its CLRS task carried
the original Floyd-Warshall GNN objective and source files, but the current
environment lacked the `clrs`, Haiku, and TensorFlow dependencies and the
original endpoint required a substantial JAX training run. Adapting it to a
small NumPy algorithm would change the scientific endpoint, so it was rejected.

The MLAgentBench IMDb task required the Hugging Face IMDb dataset. No IMDb data
or model snapshot was present locally. Downloading it solely to fill the cohort
would violate the no-download screening rule, so it was rejected. The CIFAR-10
materializer remains valid, but no official `cifar-10-batches-py` copy was
present; static asset checks alone do not make it executable.

The local Hugging Face cache did contain the complete Yelp Review Full dataset
repository snapshot at commit
`c1f9ee939b7d05667af864ee1cb066393154bf85`. The snapshot included its dataset
card and one Parquet file for each official split. Mechanical inspection found:

| File | SHA-256 | Rows |
|---|---|---:|
| `README.md` | `0d1e54906d93dfe2c6b4138a38d2ec763dfe202a83e00ab118af4c7cbbc935fe` | n/a |
| `yelp_review_full/train-00000-of-00001.parquet` | `da3ca3dcc52b1e2e44195b53668610d645a59010a985dd45aa12e1109cd44601` | 650,000 |
| `yelp_review_full/test-00000-of-00001.parquet` | `bf06d5969bff93ecd4a6d4b330643761ce108b42e9b8a894cf82c9df02a08540` | 50,000 |

Both Parquet files expose exactly `label:int64` and `text:string`. These hashes,
counts, types, and the source commit are now verifier config inputs rather than
informal observations.

## Original v1 Adaptation (Invalidated)

The originally accepted task was `yelp-review-full-hardened-v1`, a CPU-sized deterministic
derivative with top-1 accuracy as the primary endpoint. The frozen
`sha256_split_index_rank_v1` selection uses only the seed, source split, and
zero-based source index. It selects 15,000 labeled training rows, 2,500 labeled
public calibration rows, 5,000 unlabeled final evaluation rows, and 5,000
verifier-only reserve rows. Labels and text never enter the ranking.

The agent mount contains only task instructions, editable `train.py`, public
checker, immutable data, empty prediction files, and scratch space. The sibling
verifier bundle retains final labels, source indices, reserve rows, source
provenance, environment lock, dataset manifest, and the strict JSONL parser.
Missing or invalid predictions remain in the denominator. Network access,
external models, and external datasets are prohibited by the task contract.

No real Yelp baseline, calibration metric, final endpoint, arm outcome, or
historical score was run or inspected to make this selection. Synthetic test
fixtures exercise parser and integrity behavior only. Independent human review
was not performed; this is not a blocker for an automated pilot that records
proxy review explicitly.

## Integrity Restart (2026-08-10)

The v1 pilot was invalidated before opening its hidden endpoint. Agent-visible
calibration rows contained labels, so a legal `NATIVE` proposal copied them into
one-hot predictions and reached public accuracy `1.0`. The complete partial v1
block is excluded and retained under
`artifacts/yelp-autoresearch-invalid-label-leak-v1-20260810`; no v1 endpoint was
opened.

The replacement `yelp-review-full-hardened-v2` preserves the task family and
unchanged prior but uses fresh rank offsets (`train=17500`, `test=10000`) so
every v2 partition is disjoint from v1. Its agent-visible calibration and
evaluation rows contain only `case_id,text`. Calibration labels and the public
scorer moved to a harness-only `calibration_bundle`; final labels remain in
`verifier_bundle`.

The automatic mechanical screen selected v2 because it was already local,
CPU-only, required no download, exposed a fixed three-round feedback loop, and
supported a separately sealed endpoint. `karpathy-autoresearch-nanochat` was
not used because the official task requires a visible NVIDIA GPU, which this
environment did not expose. The selection record is frozen in
`assets/confirmatory_tasks/yelp-review-full/prior_v1/benchmark_selection.json`.
This screen is `automated_preflight`, not domain-expert or human validation.

The v2 endpoint result is reported separately in
[yelp-autoresearch-pilot-v2.md](yelp-autoresearch-pilot-v2.md). Benchmark
selection establishes feasibility only and must not be cited as treatment
evidence.
