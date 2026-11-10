# Controlled notice-placement evidence, 2026-11-10

The complete primary campaign is **v3**, with 108 episodes on 36 preselected
tasks. Absent/front/tail success is 22/36, 23/36 and 0/36. The prespecified
front-minus-tail result is +63.89 percentage points, exact p =
2.384185791015625e-7. The [paper-facing result](../../paper/results/notice-position-control-20261110.md)
explains the interpretation, costs and limits; front versus absent does not
establish a collaboration benefit.

## Separate execution stages

| Stage | Status and role | Evidence |
| --- | --- | --- |
| v2 smoke | 9 complete episodes; execution/integrity check, not primary evidence | [Manifest](alfworld-notice-control-20261110-v2-smoke/manifest.json), [analysis](alfworld-notice-control-20261110-v2-smoke/run/analysis.json) |
| v2 interrupted confirmation | 61 complete episodes, 1 zero-model-call infrastructure failure, 46 unattempted; no primary analysis | [Manifest](alfworld-notice-control-20261110-v2/manifest.json), [interruption record and costs](alfworld-notice-control-20261110-v2/incomplete-run.json) |
| v3 complete confirmation | 108/108 complete, no infrastructure errors; sole primary-analysis campaign | [Manifest](alfworld-notice-control-20261110-v3/manifest.json), [verified analysis](alfworld-notice-control-20261110-v3/run/analysis.json), [derived result](alfworld-notice-control-20261110-v3/derived/result.json) |

The three stage subtrees contain 314 files including their manifests. Stage
manifests record source paths, original and archived byte counts, SHA256 and
representation. The [top-level manifest](manifest.json) covers all published
files except itself. Model weights, installed environments, datasets/game
files, caches and unrelated campaigns are excluded.

Plans, source, receipts and analyses retain their original bytes. Launchers,
logs and `model-path.txt` are stored as JSON records containing their original
UTF-8 text, byte count and SHA256; encoding `original_text` as UTF-8 reconstructs
the source bytes. Local paths in these records are provenance, not portable
execution defaults. Campaign basenames are retained for byte-identical
supplementary analysis.

## Frozen design and recovery

- [Original protocol](notice-position-control-protocol.md),
  [task pool](notice-position-control-pool.json), and
  [checked exposure inventory](notice-position-control-exposure.json).
- [Pre-model superseded freezes](unrun-freezes.json): the initial unrun versions
  were superseded before model calls to fix separator/whitespace identity and
  specify the bootstrap procedure. They do not supply primary observations.
- [v3 runtime amendment](alfworld-notice-control-20261110-v3/recovery/runtime-amendment.json):
  only `/tmp` capacity changed from 2 GiB to 8 GiB after v2 filled its isolated
  temporary directory. Source, plan, tasks, order, model, prompts and budgets
  stayed unchanged. There was no partial-data reuse or outcome-driven selection.
- [108-reset capacity probe](alfworld-notice-control-20261110-v3/recovery/capacity-probe.json),
  [standard zero-model preflight](alfworld-notice-control-20261110-v3/preflight.json),
  and [execution gate](alfworld-notice-control-20261110-v3/execution-gate.json).

The original protocol's relative links were authored from `paper/`; use the
[protocol navigation](../../paper/notice-position-control-protocol.md) for
working cross-document links. Frozen protocol bytes have not been rewritten.

## Verification and reproduction

[Software checks](software-validation.json) record 3,991 passing tests,
36 skipped tests, 93 passing subtests, successful wheel construction and 25
passing clean-install checks. [The old archive verification](prior-archive-verification.json)
confirms all 473 earlier evidence files are unchanged.

[Independent offline verification](offline-verification.json) recomputed the
result in a fixed Python container with no network, only the archived v3
subtree mounted read-only, and no original model, pilot or data mount. Both
derived result files matched byte for byte. To repeat with a fresh output
directory from the repository root:

```sh
campaign=artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3
python -I -B "$campaign/notice_position_control.py" \
  --campaign "$campaign" --out "$FRESH_RECOMPUTE_DIR"
cmp "$campaign/derived/result.json" "$FRESH_RECOMPUTE_DIR/result.json"
cmp "$campaign/derived/result.md" "$FRESH_RECOMPUTE_DIR/result.md"
```

This recomputes the recorded experiment; it does not perform a fresh model run.
