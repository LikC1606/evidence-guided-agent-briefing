# Run notes

## Launch 1 (aborted)

- 2026-10-20 22:48, experiment sha256 `240345b165f40a8b78c135d05b0dbdf8215e670ad9bc09e69896b30f619a596e`.
- Aborted at 22:57 after 12 of 108 episode folders existed (11 completed), before any analysis.
- Reason: a pre-flight `summarize.py` run on the partial data raised `KeyError: 20` — the
  per-cell anytime mean indexed the row's string-keyed `anytime` dict with an integer.
- The design, inputs, host logic and target list did not change. The fix is one key cast in
  `summarize.py` (`r["anytime"][str(b)]`), the pre-registered analysis text is unchanged.
- `run/` was discarded (no episode from that launch is part of the record), `batch.log` is kept
  as `batch-aborted-1.log`, and the experiment was re-frozen with the corrected summarizer.

## Launch 2 (official)

- Re-frozen experiment sha256 `6c7525ee6984cfea7e64bb76f99f94a690a0691740bb2595da0ddcacd0a8673b`.
- Smoke episode re-run under the new pins: `h011/weak/baseline/r0`, success, 8 calls, exit 0.
- `summarize.py` verified on that single episode (exit 0) before the run directory was cleared.
- Official batch started 2026-10-20 23:00 (Asia/Shanghai).
