# ScienceWorld 13-target multifamily batch — result (2026-10-27)

Frozen config: `experiment.json` sha256 `fdc682b71df21cf1434e0ffd030eebe47d6d88f10b2081ac692cccefa4eda022` (v2).
v1 (`70e82bd1…`, parallel 32) produced zero usable episodes — every completed cell was
`infrastructure_error`/`ProviderFailure` on HTTP 429. It is retained unchanged in
`run-attempt1-provider429/` and contributes no rows.

Design: 13 targets × 3 arms (`baseline`, `egab`, `reviewg`) × 3 repeats at level `weak` = 117 episodes.
5 reused genetics targets (frozen ids/variations from `scienceworld-feedback-verified-20261021`)
+ 8 new targets from 4 previously unused families. No target was screened on model behaviour.

## Integrity

| check | value |
|---|---|
| episodes expected / found | 117 / 117 |
| code pins, input pins | match |
| repo HEAD vs pin | `35b6edc` = pin |
| response model | `deepseek-flash` only |
| weak has no demonstration | true |
| baseline selects nothing | true |
| briefed arms select one non-empty item | true (39/39 target-repeats) |
| usage incomplete | 0 |
| reasoning-call mismatch | 0 |

One infrastructure error: `s009-reviewg-r1` — HTTP 200 with `content: null`, `finish_reason: stop`
(provider returned no assistant text). Excluded per protocol, not rerun.

## Result

Episode level: success 22/39 baseline, 25/39 egab, 28/39 reviewg.
Best-score sums over 13 targets (max 300 each): baseline 2689, egab 2957, reviewg 3205.

Pre-registered primary — egab − baseline, exact two-sided sign-flip on 13 target differences:
mean gain **+6.87**, W/T/L **5/5/3**, k=8, **p = 0.461**, sign floor 0.0078.
→ **decision: `not_replicated`** (also blocked by one broken target, `n90`: 300 → 145).

Secondaries (same test): reviewg − baseline +10.28, 6/3/3, k=9, p=0.254 (12 pairs, s009 dropped);
reviewg − egab +4.06, 4/3/5, p=0.727.

Sensitivity (drop targets with any length stop): egab − baseline +6.70, 4/5/1, p=0.563.

## Why it did not replicate

6 of 13 targets are baseline-saturated (baseline three-repeat sum = 300): n70, n71, n80, n81, n90, n91.
Four of the eight new targets landed among them, so the new families bought coverage but almost no
headroom. Only n100 and n101 carried new signal.

Exploratory (post hoc, `posthoc-informative.json`), restricted to the 7 targets where the baseline
left score on the table:

| arm | W/T/L | sum diff | sign-flip p |
|---|---|---|---|
| egab − baseline | 5/0/2 | +423 | 0.203 |
| reviewg − baseline | **6/0/0** | +548 | **0.031** |

`h050` is the one cell where egab is clearly worse (−70); `n90` is where egab collapses (−155).

## Cost

30.37M tokens, 7,221 calls, 117 episodes, 3.35 h wall at 5 parallel host processes.
Per arm: baseline 8.70M / 2,108 calls; egab 7.78M / 2,095 calls; reviewg 13.90M / 3,018 calls.
12 length stops (baseline 6, egab 3, reviewg 3), all counted as ordinary failures.

## Reproduction

```
/usr/bin/python3 -I verify_freeze.py      # 21 zero-call checks, all PASS
nohup <scienceworld venv>/bin/python run_all.py > batch.log 2>&1 &
/usr/bin/python3 -I summarize.py          # writes summary.json
```

Concurrency must stay at ~2 requests/second across the two proxy keys; 3/s and above draw 429s.
