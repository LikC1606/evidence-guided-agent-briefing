# PMLBmini v14-GLMFlash preliminary results snapshot (in-progress)

- Snapshot date: 2026-09-17 UTC (matrix still running; this is a partial/immutable point-in-time snapshot)
- Output root: `artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v14-glmflash-advantage-datasets4/`
- Datasets: `horse_colic` (368x22, ratio 0.586), `vote` (435x16, ratio 0.629), `heart_h` (294x13, ratio 0.564)
- Contract: glm-flash, reasoning-effort low, 2 seeds (230824/230825), 3 folds, max-evals=3, arm source paper-source-date-v1
- Status: **partial** — only matched blocks (all three arms valid) are included. Full 54-arm results to be added when all 18 blocks + retries complete.

## Matched blocks this snapshot (5 of 18)

| dataset | fold | seed | VERIFIED | FREE | NO | VER−FREE | VER−NO |
| --- | --- | --- | --- | --- | --- | --- | --- |
| horse_colic | 0 | 230824 | 0.7549 | 0.7549 | 0.8241 | +0.0000 | −0.0692 |
| horse_colic | 1 | 230825 | 0.8359 | 0.8446 | 0.7737 | −0.0087 | +0.0623 |
| horse_colic | 2 | 230824 | 0.9583 | 0.9583 | 0.9541 | +0.0000 | +0.0042 |
| vote | 0 | 230824 | 0.9926 | 0.9926 | 0.9916 | +0.0000 | +0.0010 |
| vote | 0 | 230825 | 0.9926 | 0.9926 | 0.9916 | +0.0000 | +0.0010 |

## Partially-aggregated means (n<6 per dataset)

| dataset | n blocks | FREE | VERIFIED | NO | VER−FREE |
| --- | --- | --- | --- | --- | --- |
| horse_colic | 3 | 0.8526 | 0.8497 | 0.8506 | −0.0029 |
| vote | 2 | 0.9926 | 0.9926 | 0.9916 | +0.0000 |

Paired VER-FREE over the 5 matched blocks: mean = −0.0017 (0W / 1L / 4T).

## Caveat

Incomplete. `heart_h` has no matched block yet; horse_colic/vote have some arms still missing or
pending retry (e.g. `horse_colic/fold0/seed230825/FREE`, `horse_colic/fold1/seed230824/NO`,
`horse_colic/fold2/seed230825/NO`). Treat nothing here as a conclusion; re-aggregate from the output
root only once `matrix_execution_status.json` reports `status: ok` and all 18 blocks are matched.
