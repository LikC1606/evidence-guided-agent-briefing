# Root-cause-matched prior experiment: results

Date: 2026-10-08  
Campaign: `artifacts/pde-root-cause-prior-20261008/`  
Protocol: [`stokes-root-cause-prior-protocol-20261008.md`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/docs/stokes-root-cause-prior-protocol-20261008.md)

## Question

When an agent receives a failed numerical PDE program together with runtime evidence, does a prior that names the **root cause and an executable repair** help it choose a valid numerical repair? The experiment compared three prompt arms:

- **N**: no optional prior;
- **P**: symptom, sampling, and numerical-check card;
- **R**: root-cause/backend card identifying the installed MUMPS LU backend and requiring convergence and finiteness checks.

The two source programs were two developmental states of the same mixed Taylor–Hood Stokes task. Each arm was run three times per source state, for 18 frozen requests in total. The primary outcome was validated numerical recovery: schema-valid code, an observed converged solve, finite solver values, complete finite `Function.eval` sampling, boundary error at most 0.05, and held-out relative L2 error at most 0.01.

## Results

| arm | planned | schema-valid | finite delivery | solver-integrity | observed MUMPS | validated recovery |
|---|---:|---:|---:|---:|---:|---:|
| N | 6 | 1 | 1 | 1 | 1 | **1/6 (16.7%)** |
| P | 6 | 1 | 1 | 1 | 1 | **1/6 (16.7%)** |
| R | 6 | 6 | 6 | 6 | 6 | **6/6 (100%)** |

The matched recovery contrasts were:

- R minus N: +1 in 5/6 matched repeats and 0 in 1/6;
- P minus N: +1 in 1/6, 0 in 4/6, and -1 in 1/6.

Every validated result had the same numerical quality: relative L2 error `1.292116586249282e-6`, boundary RMSE `1.5108050023516419e-6`, 10,000/10,000 finite evaluated grid points, 37,507/37,507 finite solved-vector entries, and KSP convergence reason `4`. Thus the arm difference is in reaching a trustworthy solve, not in the accuracy of the recovered field after MUMPS is selected.

## What the agent actually did

All six R responses explicitly selected `pc_factor_mat_solver_type='mumps'`, preserved the weak form, boundary conditions, pressure gauge, mesh, and sampling interface, and added checks for positive KSP convergence and finite solved fields before sampling. They did not use zero, analytic, or nearest-finite substitutes.

The single successful N response used a broad fallback loop that eventually selected MUMPS. The single successful P response used a broad fallback sequence that also selected MUMPS. Therefore the result is not evidence that MUMPS is discoverable only with R; the evidence is that R made the correct, targeted repair reproducible across all six model draws, while N and P usually did not produce a scoreable proposal.

## Important confound: output/search behavior

Five of six N responses and five of six P responses were invalid because the model returned `null` instead of the required proposal object after consuming the 32,768-token completion limit. Their mean completion lengths were 32,031 tokens (N) and 31,019 tokens (P). R responses averaged 13,797 completion tokens and none hit the limit. The observed R advantage therefore combines information value with a change in search behavior: the root-cause card appears to focus the model on a short executable repair instead of an unconstrained solver search.

This is a useful result for EGAB design, but it is not a clean estimate of information-only causal effect. The cards were hand-authored and differ in content and wording; the campaign contains one PDE task, two developmental source states, and three uncontrolled stochastic repeats. No independent-task or venue-level generalization is justified.

## Claim supported by this campaign

For this failed Stokes program, a root-cause-matched prior that names the available backend and couples it to runtime integrity checks was operationally effective: it produced validated recovery in all six attempts, while the no-prior and symptom-card arms each produced one. The useful prior is therefore more specific than generic advice to inspect sampling or check finite values. It links an observed failure signature (`KSP reason -11` and non-finite solution) to an environment-specific, executable intervention (MUMPS) and to a falsifiable acceptance test.

The result does not establish a general EGAB success rate. A follow-up study should hold completion budget and response structure constant, then factorially separate root-cause diagnosis, backend identity, and post-solve check instructions. That decomposition is required before attributing the full 6/6 versus 1/6 gap to prior knowledge itself.

## Reproducibility artifacts

- Full machine-readable analysis: [`analysis.json`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-root-cause-prior-20261008/analysis.json)
- Frozen campaign outputs: [`pde-root-cause-prior-20261008/`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-root-cause-prior-20261008/)
- Frozen runner: [`run_stokes_root_cause_prior.py`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/scripts/run_stokes_root_cause_prior.py)
