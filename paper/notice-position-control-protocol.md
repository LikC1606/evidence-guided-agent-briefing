# Controlled ALFWorld notice-placement study

The authoritative protocol frozen on 2026-11-10 is the
[original protocol](../artifacts/notice-position-control-20261110/notice-position-control-protocol.md).
Its bytes and the frozen selection inputs are preserved together in the
[campaign archive](../artifacts/notice-position-control-20261110/).
This page is navigation, not a replacement protocol or a protocol amendment.

The study compares an identical optional-collaboration notice placed before the
native transcript or before its continuation marker, with a no-notice control.
It specifies 36 confirmation targets and 108 episodes, excluding the 30 targets
listed in the checked exposure manifests. These are known-exposure-excluded
`valid_seen` targets within the six existing families.

The [complete result](results/notice-position-control-20261110.md) is now available:
absent/front/tail succeeded on 22/36, 23/36 and 0/36 targets. The primary
front-minus-tail contrast is +63.89 points, exact p = 2.384185791015625e-7.
The original confirmation stopped at an infrastructure error; the complete v3
replacement used the identical plan with only a documented temporary-storage
capacity change. The original protocol remains unchanged. See the
[runtime amendment](../artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/recovery/runtime-amendment.json)
and [separate stage records](../artifacts/notice-position-control-20261110/README.md).

## Frozen records

| Record | SHA256 |
| --- | --- |
| [Protocol](../artifacts/notice-position-control-20261110/notice-position-control-protocol.md) | `fd632fe260599143c46a694c4f813057d7d1ddf695556e3a928c2b21e171d9f9` |
| [Exposure inventory](../artifacts/notice-position-control-20261110/notice-position-control-exposure.json) | `375bf9085fdda41ad672a9687612f6983ee2c1e461e99d032462fb1fbab1618c` |
| [Task pool](../artifacts/notice-position-control-20261110/notice-position-control-pool.json) | `33e29f6edbcef6e62cff59fd8752b86b4b02949d0c8a6d45f6c278c51644f260` |

The [paper task-pool copy](notice-position-control-pool.json) retains the same
bytes. The archived exposure inventory retains original machine paths as
provenance; those paths are not portable execution defaults. Relative links
inside the unmodified archived protocol were originally based in `paper/`;
the related documents are the [research audit](decision-point-review-corrections.md)
and the [historical placement record](alfworld-notice-position.md).

## Reproduction entry points

Use [the selection script](analysis/prepare_notice_control.py) with the archived
exposure inventory and pinned local pilot assets. The existing checked inventory
also validates the hashes of its recorded source manifests.

```sh
python paper/analysis/prepare_notice_control.py \
  --pilot-root "$PILOT_ROOT" \
  --exposure artifacts/notice-position-control-20261110/notice-position-control-exposure.json \
  --out paper/notice-position-control-pool.json --check
```

[The controlled-study analyzer](analysis/notice_position_control.py) verifies
campaign copies against their frozen hashes. Consult the original protocol for
execution gates, budgets, primary inference and failure accounting. Preflight,
smoke and confirmation records must keep their separate identities and costs.
