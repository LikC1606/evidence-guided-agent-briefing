# S29 - structural + exception diagnostics on the hard core

Held-out 12 SciCode test problems / 85 sub-steps, glm-flash, R=3, three same-session arms that
differ only in the evidence channel. Full write-up: `plan/egab-stronger-20261006/SURVEY.md` Part XIV.

| arm | evidence channel | brief | steps/85 | acc |
|---|---|---:|---:|---:|
| `egab_v3` (control) | incumbent (`diff vs expected: values differ`) | routed units | 49 | 57.6% |
| `egab_v5` | structural + per-check exception | routed units | 48 | 56.5% |
| `feedback_struct` | structural + per-check exception | none | 51 | 60.0% |

- Paired sub-step: `egab_v5` vs `egab_v3` -1 (7/6, p=1.00); `feedback_struct` vs `egab_v3` +2
  (3/5, p=0.73). Null.
- **Zero of the 15 never-passed sub-steps flipped** (`scripts/audit_never_passed.py`).
- The `60.4` case study: under the structural channel the model switched from `round` to `ceil`
  (0/3 -> 2/3) because the diagnostic stated the shape difference, and still failed on
  `len(positions2)` - the prompt asks for N particles, the reference wants the full
  `ceil(N^(1/3))^3 = 27` grid, and the model's first ten coordinates match the target exactly.
  `ceil` + cell centres scores 3/3, so the step is reachable only through the reference's private
  convention.
- Hard-core classification: 3 of the 15 are under-specified conventions (`60.4`, `73.6`, `73.7`),
  12 are genuine capability failures (`66.6`/`69.2`/`69.5`/`69.7` wrong by 1e1-1e2 on scalars;
  `66.1`/`68.5`/`68.8`/`73.9` mismatch 72-100% of elements; `68.3` within 1e-3-1e-2 of tolerance;
  `57.5`/`73.8` do not execute at all).

Reproduce: `python scripts/analyze_scicode_s29.py`; audits with `scripts/audit_hard_steps.py` and
`scripts/audit_hard_conventions.py`. Runs: `--arm {egab_v3,egab_v5,feedback_struct} --split test
--ids 11,58,57,63,60,64,65,66,68,71,69,73 --rounds 3 --model glm-flash`.
