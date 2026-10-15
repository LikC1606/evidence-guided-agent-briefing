# Stokes prior-component factorial: results

Campaign: `artifacts/pde-stokes-prior-factorial-20261008/`  
Protocol: [`stokes-prior-factorial-protocol-20261008.md`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/docs/stokes-prior-factorial-protocol-20261008.md)

## Design

This cohort held the provider budget fixed at 24,576 completion tokens and
separated the previous root-cause card into four conditions:

- **N**: no optional card;
- **B**: executable backend fact only: MUMPS is installed and the PETSc option
  that selects it;
- **D**: diagnosis only: KSP `-11` and a zero-finite solution vector indicate
  factorization failure before sampling;
- **R**: diagnosis, MUMPS action, and post-solve integrity checks.

There were two source states of one failed Stokes task, three repeats per state,
and 24 planned requests. The primary outcome was validated numerical recovery,
which requires an observed converged solve, finite solved vectors, full finite
`Function.eval` coverage, agreement with the returned field, boundary RMSE at
most 0.05, and held-out relative L2 at most 0.01.

## Primary results

| arm | planned | schema-valid | finite delivery | solver-integrity | observed MUMPS | validated recovery |
|---|---:|---:|---:|---:|---:|---:|
| N | 6 | 1 | 0 | 0 | 0 | **0/6 (0%)** |
| B | 6 | 6 | 6 | 6 | 6 | **6/6 (100%)** |
| D | 6 | 0 | 0 | 0 | 0 | **0/6 (0%)** |
| R | 6 | 5 | 5 | 5 | 5 | **5/6 (83.3%)** |

All 11 validated recoveries used MUMPS and passed the same numerical gate. Their
relative L2 error was `1.292116586249282e-6`; boundary RMSE was
`1.5108050023516419e-6`; all 10,000 grid points were covered by finite observed
vector evaluations; and the observed solve had 37,507 finite values with KSP
reason `4`.

Matched recovery contrasts against N were:

- B−N: +1 in all 6 pairs;
- D−N: 0 in all 6 pairs;
- R−N: +1 in 5 pairs and 0 in 1 pair.

## Completion and failure behavior

The fixed budget removed the previous 32,768-token ceiling but did not make all
conditions equally deliverable. N had five `finish_reason=length` responses at
24,576 completion tokens; its one completed response failed before solving
because it treated `agent_knobs` as a dictionary although the case supplied a
list. D had six length-truncated responses and no schema-valid proposal. R had
one length-truncated response and five successful proposals. B had six successful
proposals and no length truncation.

This means the factorial identifies a practical component effect on **budgeted,
validated repair delivery**. It does not identify an information-only causal
effect conditional on an already completed proposal: D never produced a
scoreable program, and B/R differ in card content and wording as well as the
presence of checks. The result is still sharper than the prior cohort because
the backend action is isolated from the diagnostic explanation and the token
budget is identical across arms.

## Interpretation for EGAB

The strongest evidence points to a prior representation with three properties:

1. it names an environment capability that is actually available;
2. it gives the exact executable configuration change;
3. it lets the agent stop searching and produce a compact repair.

The abstract statement “the failure is in factorization before sampling” did not
produce a usable repair under this interface. Adding post-solve checks to the
backend action did not improve the observed success rate over B in this cohort;
R was slightly lower because one response exhausted the budget. Checks remain
valuable for validity, but this experiment does not show that they cause the
repair choice.

The claim boundary is narrow: one PDE task, two source states, one model, three
uncontrolled repeats, and researcher-authored cards. The next useful experiment
is to keep the executable backend action fixed and independently randomize the
presence of checks and the verbosity of the card across several independent PDE
tasks. That would test whether checks improve numerical integrity after an agent
has already selected the right intervention.

## Artifacts

- Machine-readable analysis: [`analysis.json`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-stokes-prior-factorial-20261008/analysis.json)
- Frozen campaign: [`pde-stokes-prior-factorial-20261008/`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-stokes-prior-factorial-20261008/)
- Runner: [`run_stokes_prior_factorial.py`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/scripts/run_stokes_prior_factorial.py)
