# Cross-task executable action and check ablation: results

Campaign: `artifacts/pde-action-checks-cross-task-20261008/`  
Protocol: [`pde-action-checks-cross-task-protocol-20261008.md`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/docs/pde-action-checks-cross-task-protocol-20261008.md)

## Design and integrity gates

The cohort contains five frozen failure states from three task identities: one
convection-diffusion API failure, one transient heat API failure, one Poisson
sampling failure, and two developmental states of the same Stokes task. Each
state received two independent requests in each arm. The provider was
`deepseek-flash` at `http://47.114.62.223/v1`, temperature 0.6, and a fixed
24,576 completion-token budget. The frozen plan contains 20 requests and has
freeze hash `0f7a3dbbea71dbba483f0eeca8c1e0666f79bba1ad93be0af63ad02f4580decc`.

The deterministic preflight passed all five states: every patched program
returned the required finite shape and passed the held-out threshold. The
model cohort was then run once per planned cell; all 20 results were recorded.

## Results

| arm | planned | schema-valid | finite delivery | validated recovery |
|---|---:|---:|---:|---:|
| A: executable action | 10 | 10 (100%) | 9 (90%) | 9 (90%) |
| AC: action plus checks | 10 | 10 (100%) | 8 (80%) | 8 (80%) |

The paired validated-recovery contrast was AC minus A = -1 for one
convection-diffusion repeat and 0 for the other nine pairs. The two arms had
identical validated outcomes in heat, Poisson, and both Stokes source states.
All successful recoveries passed the same held-out relative-L2 gate; their
errors were approximately `1.10e-6` (convection-diffusion), `7.03e-5`
(heat), `8.82e-6` (Poisson), and `1.29e-6` (Stokes).

## Failure audit

All 20 proposals were schema-valid and stopped normally. The three failures in
finite delivery were execution-contract failures:

- one AC convection-diffusion proposal called `case_spec['agent_knobs'].get`
  although that field is a list;
- two Stokes proposals omitted the required `element_degree` key in
  `solver_info`.

These failures do not establish that verification checks harm numerical
accuracy. They show that a check card did not guarantee compliance with the
runner interface, and that the current output contract is a separate source
of failure from the PDE repair itself.

## Interpretation

In this small, fixed-state cohort, adding a generic post-solve check card to an
already concrete executable action did not improve validated recovery. The
action-only arm was one recovery higher, because it avoided one interface
failure. The result supports a narrower design claim: **an effective prior must
encode the exact repair and the exact delivery contract together**. A generic
request to check convergence, finiteness, and coverage is not sufficient when
the agent can still violate the case-spec or `solver_info` schema.

This is descriptive evidence, not a general success rate. It covers three task
identities, five frozen states, one model, two repeats, and researcher-authored
cards. The next experiment should keep the executable repair fixed while
separately randomizing a compact interface contract and the numerical checks;
the primary endpoint should report both repair correctness and delivery-contract
compliance.

## Artifacts

- Machine-readable analysis: [`analysis.json`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-action-checks-cross-task-20261008/analysis.json)
- Frozen campaign: [`pde-action-checks-cross-task-20261008/`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/pde-action-checks-cross-task-20261008/)
- Runner: [`run_pde_action_checks_cross_task.py`](/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/scripts/run_pde_action_checks_cross_task.py)
