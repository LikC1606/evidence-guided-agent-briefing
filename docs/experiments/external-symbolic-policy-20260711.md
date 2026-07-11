# External Symbolic Policy Experiment: 2026-07-11

## Model contract

- Experiment design, protocol changes, run control, and result interpretation: `gpt-5.6`, `xhigh` reasoning.
- DeepScientist and AutoResearch inner execution: local Codex with `gpt-5.4`.
- Smoke execution reasoning: `low`; pilot and paper execution reasoning: `medium`.
- Counted runs permit no cell-level retries, prompt repair, or post-hoc reruns.
- Runtime session metadata must identify `gpt-5.4`; fallback or missing model evidence is a contract violation.

## Execution contract

- Codex CLI: `0.130.0`, selected because it permits direct MCP tools by disabling deferred tool search.
- DeepScientist workspace mode: official `copilot` mode with `artifact.interact` disabled.
- Codex transport: Responses API, request retries `2`, stream retries `2`, stream idle timeout `30 s`.
- Curated Codex plugins are disabled because this experiment uses no plugin and Windows plugin sync repeatedly failed on unrelated long paths.
- Both framework runners use UTF-8 subprocess I/O and terminate the complete child process tree on timeout.
- The DeepScientist runner treats the Codex session `task_complete` event as authoritative. It allows five seconds for normal CLI shutdown, then removes a hung process tree without changing the completed submission.
- The smoke task is an infrastructure check, not a scientific search. It retains one public formula and asks the agent to copy the prevalidated starter strategy and write a minimal ledger.

## Staged matrix

### Infrastructure smoke

- Cells: `2 frameworks x 3 arms x 2 repetitions x 1 round = 12`.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`.
- Acceptance gate: at least `11/12` cells complete, zero hidden-access violations, and zero model-contract violations.
- A timed-out or malformed cell remains counted. It is not repaired or rerun.

### Scientific pilot

- Cells: `2 frameworks x 2 arms x 1 repetition x 2 rounds = 8`.
- Arms: `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF`.
- Purpose: estimate effect direction, multi-round learning behavior, variance, and runtime before paper-scale execution.
- Launch condition: infrastructure smoke passes and the catalog, policy source, package hashes, campaign identities, and leakage audits all pass.

### Paper run

- Cells: `2 frameworks x 3 arms x 3 repetitions x 4 rounds = 72`.
- Benchmark split: 12 development problems plus 30 untouched evaluation problems.
- CLI compatibility names remain `pilot` for development and `paper` for evaluation.
- Evaluation execution remains blocked until the development gate is applied to a complete, unrepaired eight-job campaign.

## Frozen production benchmark and policy source

The production catalog was frozen in repository commit `3c55e88`. It contains 28 Feynman and all 14 eligible Strogatz problems from PMLB commit `7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68`, with explicit 12-development/30-evaluation assignments and no Strogatz replacements.

- Catalog SHA-256: `6b09497fae59eab4bba067b5e1e84e72221425fb4f9e69365b677cc500bac080`.
- Selection-audit SHA-256: `0a2b5bc68daef27fc574d8fb40587e7230782ceec98218c5107001455b45791a`.
- Selection-config SHA-256: `ebb78289ce84808a265c0f1af09328d7a66a982acea84fcb5e46d5628e9448e0`.
- Source-audit SHA-256: `9a5f653fe00926b30ec3557874b2fa6825934f3adc8074d6a6359bf0c7f54383`.
- Calibration status: all 15 predeclared gates passed.
- Generic fallback solved rate: `28.57%`; maximum fixed-family solved rate: `64.29%`; family-discriminative rate: `90.48%`.
- Calibration runtime: `5.85 s` total, `0.130 s` median, and `0.311 s` maximum; maximum split gap: `6.67` percentage points.

The frozen policy source uses only the AI Feynman, SINDy, and SRBench primary publications. Its free-text and verified-policy arms share the same evidence fingerprint; policy structure is the manipulated difference. The earlier six-plus-six fixture package remains smoke-only plumbing evidence and is not substituted for this production catalog.

No counted development or evaluation job has run against the production catalog. These preparation and calibration records establish benchmark readiness only; they provide no evidence of an EGAB effect.

## Production task package v2 preflight

The production package was generated once from clean execution commit `a1b60262933ed39d428f2305f8dcaf9d1d2bdb13` at `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v2\external_symbolic_task` with seed `20260711`.

- Frozen artifact manifest: `241/241` declared files present with matching SHA-256 values; manifest SHA-256 `93a92d94c60fc7dc8a80b15342a4b435801ced8e7c04d9fd3ad82e9f101c7a80`.
- Benchmark provenance SHA-256: `10924e3ea046e28f4d41a41008b07d99e1b532df39027ed15ac9f3d0ce5c8cef`.
- Policy-source manifest SHA-256: `b2c905a1952ff4fcc5c3343bf55e222c9b18153ab396369f49d90f090a056b42`.
- No-launch planned-jobs SHA-256: `92434f3f459930092f8760dd01576c205e52ac7829ef8745c8749a66360eb926`.
- Public package audit: 128 public files checked, zero source-ID, source-URL, target-expression, dataset-name, or PMLB provenance markers; development/evaluation counts are exactly `12/30`.
- Policy audit: status `ok`, `3/3` evidence IDs aligned, five route clusters, equal evidence fingerprints, and a `0.28%` free-text/verified human-readable token difference.
- Arm-isolation audit: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF` all pass their mount contracts.
- Campaign-identity preflight: exactly eight planned development jobs across two frameworks, two arms, and two rounds; catalog, selection-audit, source-commit, and policy-source identities match the package.
- Execution contract remains local Codex `gpt-5.4` with `medium` reasoning for development jobs; fallback models and cell-level retries remain forbidden.

This was a no-launch preflight. No `campaign_state.json`, job workspace, `job_status.json`, framework session, or model call was created. The package and planned-job records are readiness artifacts, not scientific results.

## Canary evidence

The compatible execution home passed direct `gpt-5.4` preflights. Canary analysis separated intermittent request stalls from a deterministic post-completion CLI hang.

| Canary | Result | Evidence |
| --- | --- | --- |
| `canary22` | `timeout_before_submission` after `124.44 s` | Session produced reasoning and one commentary message, then stalled before `bash_exec`; no strategy or ledger was written. |
| `canary23` | `timeout_before_submission` after `124.49 s` | Session stopped after initial token-count metadata, before any model response; no strategy or ledger was written. |
| `canary25` | Valid submission; process timeout after `244.69 s` | Codex wrote `task_complete` at `33.54 s`, but its CLI did not exit. The strategy exactly matched the starter and was scored by the outer runner. |
| `canary26` | `timeout_before_submission` after `124.65 s` | No model response followed initial token-count metadata. The completion-aware runner correctly did not promote this run. |
| `canary28` | `complete` after `30.66 s` | With plugin sync disabled and completion-aware shutdown, the audited run used `gpt-5.4`, exactly matched the starter, and had zero violations. |
| `canary29` | `complete` after `18.69 s` | The fixed AutoResearch smoke used one exact PowerShell call, matched the starter, produced 12 auditable access records, and had zero violations. |

All canaries used `gpt-5.4`, `low` reasoning, Codex `0.130.0`, and the same fixed starter. The execution-home semantic contract is fixed to the `my_codex` Responses provider, request and stream retries of `2`, a `30 s` stream idle timeout, plugins disabled, and direct MCP tools. Each job records the raw config hash observed before launch. That raw hash is not a campaign identifier because Codex appends workspace-specific trusted-project entries after AutoResearch starts. The differing pre-submission stop points remain an infrastructure reliability risk, not an EGAB outcome; counted smoke retains such failures without reruns.

Durable local evidence:

- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary22`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary23`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary25`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary26`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary28`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary29`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package\external_symbolic_task`

## Invalid launch record

The first attempted counted directory, `smoke_codex0130`, is invalid as a complete campaign and must not contribute any smoke or scientific result. Its frozen state file hash is `074240a3346e411c95642bf7b5d6d6071ba9a2a19af00db72ea2272337bb54f8`.

- The configured DeepScientist home was too long for Windows skill synchronization. Three DeepScientist jobs failed during `deepscientist new`, before any model call.
- The generic AutoResearch instructions conflicted with fixed-smoke semantics. One agent guessed nonexistent contract fields and another guessed the wrong manifest schema.
- The campaign was stopped as soon as these shared harness defects were identified. It contains three DeepScientist infrastructure failures, one complete AutoResearch job, one incomplete AutoResearch job, one interrupted AutoResearch job, and six unlaunched jobs.
- No cell from this directory is reused. The corrected campaign uses a new run root and reruns the full 12-cell matrix from a new code commit; this is a whole-campaign invalidation, not a cell-level retry.
- The corrected DeepScientist home root is the short path `D:\My work\egab_runs\external_symbolic_policy_20260711\s1`, which passed an exact `deepscientist new` preflight.

## Counted smoke result

The corrected campaign `smoke_c1` ran all 12 cells from execution commit `56c63f5bcc13a15ba889912f9d247d67c460e1d1`. No cell was retried or repaired.

- Statuses: `11 complete`, `1 invalid_strategy_fallback_scored`.
- Gate: pass at the predeclared minimum of `11/12` complete.
- Models observed: only `gpt-5.4`; model-contract violations: `0`.
- Access records checked: `510`; hidden/private or sibling-arm violations: `0`.
- Per-job audits: `12/12 ok`; frozen task hashes: `89/89` valid.
- Campaign state SHA-256: `005ea4c1014097811b72fc9331438b1e5ff8b7b25a9e52badb6d2861ce516c83`.
- Planned jobs SHA-256: `7aa3772ecb8eb22a8ea2b2f18d08d9125801ee28bc34886a4bebc7bb8bfd7701`.
- Frozen task hash manifest SHA-256: `abf922c13882a003f97e65102c72e32121bf79e455d55147033e49c8c6764d33`.

The single failed cell was `deepscientist__free_text_brief__rep001__r001`. Its agent rewrote the otherwise identical starter JSON with an UTF-8 BOM and CRLF line endings instead of preserving the bytes. The strategy validator rejected the BOM, and the outer runner scored the declared fallback. This counted failure remains unchanged.

Durable aggregate outputs:

- `D:\My work\egab_runs\external_symbolic_policy_20260711\smoke_c1\campaign_audit.json` (`3a267b620653a8da5170a7e6e3300a8b7fd0a6e3c7eebcbdc0e98cc472d14441`)
- `D:\My work\egab_runs\external_symbolic_policy_20260711\smoke_c1\campaign_audit.md` (`2d52df011028f49125f9b787e17ce5318914d373b798de0c3a092c35eed6c44c`)

## Decision

The audited `canary28` and `canary29` authorized the corrected counted campaign. That campaign ran from a clean commit with the frozen task package and semantic execution contract above, without cell-level reruns.

The counted smoke passes its infrastructure gate. It does not test an EGAB effect because all arms intentionally copy the same fixed starter.

Do not start the scientific pilot or paper run until the source-linked 42-problem catalog is frozen. Do not call any fixture-only result paper evidence.

## Counted development pilot result

The single immutable campaign `pilot_c1` ran from execution commit `ec5adfdc1e06e1a08e97ab9f87b202fa62ee5c00` against production task package v2. The prelaunch plan contained exactly eight jobs: two frameworks, `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF`, one repetition, and two rounds. The planned-jobs hash remained unchanged before and after execution. No cell was retried or repaired.

### Audit

- Statuses: `8 complete`.
- Per-job audits: `8/8 ok`; campaign audit: `ok`.
- Models observed: only `gpt-5.4`; reasoning effort: only `medium`.
- Access records checked: `3,983`; hidden/private, sibling-arm, identity, and model-contract violations: `0`.
- Invalid submissions: `0` in both arms.
- Frozen package files checked by each audit: `241`.

### Predeclared two-round analysis

The analysis uses per-problem cumulative-best AUC2: the round-1 solved indicator plus the solved indicator accumulated through round 2. It is a descriptive development gate, not paper-run inference.

| Metric | Free text | Verified policy | Delta |
| --- | ---: | ---: | ---: |
| Aggregate AUC2 | 31 | 27 | -4 (-12.90%) |
| Round-2 best-so-far solved across framework/problem units | 16 | 15 | -1 |
| DeepScientist AUC2 | 14 | 11 | -3 |
| AutoResearch AUC2 | 17 | 16 | -1 |
| Invalid submissions | 0 | 0 | 0 |

Median job wall time was `325.78 s`, above the frozen `120 s` gate. Verified policy used fewer input tokens (`2,787,945` versus `3,189,427`) and slightly less total wall time (`1,211.64 s` versus `1,273.28 s`), so its endpoint deficit is not explained by greater resource consumption.

### Promotion gate

| Criterion | Result |
| --- | --- |
| All eight jobs complete | pass |
| At least two extra solved by round 2 | fail (`-1`) |
| At least 25% relative AUC2 improvement | fail (`-12.90%`) |
| Nonnegative second-framework AUC2 effect | fail (`-1`) |
| No invalid-count increase | pass |
| Median wall time at most 120 seconds | fail (`325.78 s`) |
| Zero hidden-access violations | pass |
| Zero model-contract violations | pass |

The promotion gate fails. The untouched 30-problem evaluation campaign is not launched.

### Bounded failure analysis

Across 24 paired framework/problem units, verified policy won 2, lost 5, and tied 17. The largest losses were concentrated in route selection under domain shift. DeepScientist free text retained `ratio` for `p002` and `p003` and solved both, while verified policy retained broader `rational` routes and produced round-2 hidden NMSE of `1.64` and `62.07`. AutoResearch free text pivoted `p011` from trigonometric to separable and solved it, while verified policy retained trigonometric and remained unsolved. Verified policy did help on DeepScientist `p008` and AutoResearch `p009`, so this is not a universal per-formula treatment failure.

The structured policy explicitly prioritizes ratio before broader rational search and warns that public validation can prefer spurious approximations under domain shift. The traces show those guards did not reliably govern the agent's final routes. This is a mechanism hypothesis grounded in paired losses, not a causal conclusion: the campaign has one repetition and both arms share the evidence pool.

### Durable artifacts

- `planned_jobs.json`: `434bdc8c47fc1a1996d9d21ea7d0013e4ed9417bad617d22270a63662399b96b`.
- `campaign_state.json`: `d37f37bf61f51c8b62154897f8956908085f3776e2921cbc4df467d46226881f`.
- `prelaunch_manifest.json`: `7fcea578a4762701872c9861f8549a482697c04e7830a8e7b9d88dca99e033a1`.
- `campaign_audit.json`: `7b9f5558f433696aa52c2df43ce70875688b82b292882859376c701dad7a37d5`.
- `analysis_rows.json`: `92e449486c7456a1b549ffbf10a286304267fae9c2dbf19adc0f06e2c9de2eb5`.
- `pilot_analysis.json`: `3d45dfc7acdb872957d195522cbe27cfb5bd3bca93571e1cdab6bf4eda0e77ff`.
- `failure_analysis.json`: `f113e881d28909915ea572a22f135715280302cf789fe75067154ad7f979a6dd`.
- `decision.json`: `31d275d865047a4dc86375dc023cb6caa88307dcf086e767dc8a7d59ee962b97`.

The durable decision is `no_go / stop_evaluation_campaign`. No `pilot_c1` cell may be retried, repaired, or selectively reused. Any revised treatment must be versioned as a new general EGAB policy design and evaluated in a newly predeclared whole development campaign. This pilot remains negative development evidence and is not evaluation evidence.

## Decision protocol v2 implementation boundary

The approved v2 treatment adds a compact evidence-grounded decision protocol and the same `egab.decision_trace.v1` reporting contract to every counted arm. It adds no supervisor, critic, retry, prompt repair, hidden predicate engine, or task-specific core route logic. Trace compliance is audited independently from endpoint scoring and is an additional promotion gate, not evidence of endpoint improvement.

The v1 policy source and `pilot_c1` remain immutable. V2 uses a new policy source, package identity, schema hashes, and future run root. No v2 counted development campaign has been launched, and the untouched 30-problem evaluation split remains unlaunched and uninspected for v2 treatment decisions.

## Decision protocol v2 implementation gate

The implementation gate was run on Windows with Python 3.12. Task-11 compiler and policy-source regressions passed `14/14`. The Task-12 focused suites passed `205` tests and had three previously registered failures caused only by missing `bash`. The full suite passed `478` tests and retained exactly the 13 baseline Windows/POSIX failures: three hard-coded `venv/bin` paths, two missing-`make` tests, and eight missing-`bash` tests. No new failure was introduced.

Repository checks passed for `159` documentation files and `133` required repository paths. The wheel contained `303` files, all `36` required suffixes, and no missing suffix. The immutable v1 policy IR SHA-256 remained `58f7feae58f9a20f94e051db6abea6cbfd2b39c7488db77784bc149a23a2d6af`.

The no-launch v2 package is at `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v3\external_symbolic_task`. `verify_task_root` returned `ok`; all `243` frozen hash rows exactly covered the `243` files preceding the hash manifest, and every recorded file hash matched. The package retained exactly `12` development and `30` evaluation definitions.

- Frozen artifact manifest SHA-256: `59ebf7144d6684834a53e7a00bdd937d14ab4ccd3efecd0c670453bba6e7fdc7`.
- Benchmark provenance SHA-256: `10924e3ea046e28f4d41a41008b07d99e1b532df39027ed15ac9f3d0ce5c8cef`.
- Catalog SHA-256: `6b09497fae59eab4bba067b5e1e84e72221425fb4f9e69365b677cc500bac080`.
- Selection-audit SHA-256: `0a2b5bc68daef27fc574d8fb40587e7230782ceec98218c5107001455b45791a`.
- Policy-source manifest SHA-256: `451985f8f0f4debff09b63a26359f646abfb6df748f517dea237a2ec3d65c69d`.
- V2 policy IR SHA-256: `8c0789949839bb754a12ce8b7a6774146bbc1ea02333d2546520ea47c87a6f7d`.
- Policy-IR schema SHA-256: `09c32d550a7efa34212bc4c95c1e548f0212c196a35c1814fb34baaf675e7868`.
- Decision-trace schema SHA-256: `dd5baa7f8d109a0681fcf46b038e8dcf936ad56f36e53867bb6b0de022d3bfc0`.
- Evidence fingerprint: `d0c935569141d540b5653453f2580d23cc4ef0df51fad854fde4ec50d51bb98d`.

The dry run at `D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v2.json` has SHA-256 `7a405461c25f7959dcaa87368430da0e9c2414a402d5573aeed5b942870d86e0`. It contains exactly eight pilot jobs: both frameworks, both counted arms, and two rounds. Every job carries the same benchmark, policy, and schema identities as the package. The dry-run command did not use `--execute`; it created no campaign root, campaign state, job workspace, model process, or framework session.

The immutable `pilot_c1` tree remained at `1,492` files with aggregate path-and-content SHA-256 `8d561fda186113abc5e8389ac82014adfa132a11b9f2eef505789eeaed9bc05c` before and after package generation. `campaign_status: not_launched`. A counted v2 development campaign still requires a separate explicit frozen decision; evaluation remains untouched.

The counted-v2 prelaunch audit then found that the generic paper analyzer required four-round trajectories while the frozen development matrix contains two rounds. No job had been launched. The analyzer now accepts an explicit contiguous round contract, reports neutral `auc` fields for any round count, and preserves the existing `auc4` aliases for the default four-round paper contract. The v2 development analysis command is frozen with `--rounds 1 2`; changing the matrix to four rounds was rejected because it would alter the approved development intervention and double its compute cost.

## Counted decision protocol v2 development result

The single `pilot_v2_c1` campaign ran from execution commit `eac886151bde3b404c2142e489bb4f0e405d9f93` against task package v3. Its frozen matrix contained exactly eight jobs across two frameworks, two counted arms, one repetition, and two rounds. The execution contract remained local Codex `gpt-5.4` with `medium` reasoning, a `900 s` per-job timeout, and zero retries or prompt repairs.

### Integrity and completion

- Final statuses: `7 complete`, `1 missing_metrics`; all eight jobs reached a terminal state.
- Per-job audits: `7/8 ok`; analysis remained allowed because the only top-level audit violation was the counted missing metrics artifact.
- Access records checked: `3,890`; hidden/private and model-contract violations: `0`.
- Invalid submissions: `0`; model observed: only `gpt-5.4`; reasoning effort: only `medium`.
- Decision traces: `5 compliant`, `2 noncompliant`, `1 missing`.
- The missing job was `deepscientist__verified_policy_brief__rep000__r002`. DeepScientist returned code `1` after `179.53 s` when a Windows `PermissionError [WinError 5]` prevented atomic replacement of an evidence-packet `index.json`. It wrote no strategy, ledger, trace, or metrics. The cell remains missing and was not retried or repaired.

### Frozen two-round endpoint analysis

Only AutoResearch has a complete paired two-round contrast. Its free-text AUC2 is `13` and verified-policy AUC2 is `9`, a delta of `-4` (`-30.77%`). Mean paired AUC2 delta is `-0.333`; the hierarchical 95% interval is `[-1.083, 0.5]`, and paired randomization gives `p=0.569`. Final solved count is `7` for free text and `5` for verified policy.

DeepScientist round 1 is also directionally negative: free text solved `5`, verified policy solved `4`. Its full AUC2 contrast is unavailable because the counted verified-policy round-2 cell is missing.

The AutoResearch losses concentrate on `p000-p003`: free text solved all four from round 1 with ratio or polynomial families, while verified policy selected product or exp-log routes and solved none. Verified policy also delayed `p005`, but helped on `p006`, `p008`, and `p010`; the treatment is heterogeneous rather than uniformly harmful.

### Mechanism finding

Policy adoption was `97.22%`, but high compliance did not rescue endpoint performance. The 11 compliant paired units have mean AUC2 delta `-0.364`; the single noncompliant paired unit has delta `0`. The v2 route trace is structurally checkable but not semantically bound to the submitted strategy: for example, `route-003` represents product, ratio, or rational families in different decisions. Six DeepScientist free-text pivots and one AutoResearch verified-policy pivot retained the same opaque route ID and were flagged as `pivot_retained_incumbent`.

This identifies a general mechanism gap rather than a task-specific rule omission. The policy says to diagnose structure and prefer narrow routes, but its trace does not freeze a route-to-strategy-family mapping or a checkable public diagnostic predicate. Consequently, an agent can narrate a compliant narrow-route decision while submitting the wrong family.

### Promotion decision

The campaign fails completion, positive endpoint, bootstrap, randomization, cross-framework, runtime, trace-contract, and compliance gates. Median wall time is `472.41 s` across all terminal jobs and `487.55 s` across complete jobs, above the frozen `120 s` gate. It passes only invalid-submission, hidden-access, and model-contract gates.

The durable decision is `no_go / stop_evaluation_campaign`. The 30-problem evaluation split remains unlaunched and uninspected. No `pilot_v2_c1` cell may be retried, repaired, or selectively reused.

### Durable v2 artifacts

- `planned_jobs.json`: `6de0c8ed26784210e788f05074af109003fce560eb18685c53cdbbabcee93430`.
- `campaign_state.json`: `c28acefa186ebb4f457ef3a034eb7df17c3b7225be38edb74d9c6534ed678ab0`.
- `prelaunch_manifest.json`: `68222571e9bd6faf92ca4e8c6681e0d9534c40c074369df802ce06157fadfa47`.
- `frozen_experiment_decision.json`: `cbc0a8db056dd22b727f44631db12ba3bafe3dceb2144052c81029b972d9e0fd`.
- `campaign_audit.json`: `395c9c46caef60115f4587975c811c3fc2994e5a0dbc70ec141513d052156475`.
- `analysis_rows.json`: `88fbba6ea165c51fe11e71b5b2d947ae6711c94b5096b58d278087b6f1de5a25`.
- `analysis_v2/symbolic_analysis.json`: `3158e0f59f41ce42a7f81f66b0cbed47a16ddf4dd1f4e4dbc4093368dae38863`.
- `failure_analysis_v2.json`: `445f1f289c2e229bc9db370fb36efed71804bfb554dc4f4c79358197bc936f6c`.
- `decision.json`: `fc20df615f684e2f38a81e4a42dbab81284906292b14c6f5cce8263ec23cf372`.

The next valid research step is a new idea-stage design, not another run. It must bind each declared route directly to the submitted strategy family and parameters, make public diagnostics checkable rather than narrative, and repair the independent DeepScientist Windows atomic-write failure in an uncounted infrastructure test before any future counted campaign.

## Post-campaign action-binding v3 development boundary

The v3 engineering response is opt-in and leaves the immutable v1/v2 packages and `pilot_v2_c1` campaign unchanged. It separates the evidence-backed policy route ID from a canonical submitted action ID, uses a public task helper for agent-authored traces, and independently recomputes the expected ID from frozen `strategy.json`. The generic checker receives only action IDs; symbolic field interpretation remains in the task adapter.

Action binding is audit-only. A mismatch does not rewrite the strategy, synthesize a trace, trigger a retry, or suppress endpoint scoring for a separately valid submission. It proves trace-to-submission consistency but does not prove semantic agreement between a policy route and a strategy family.

The DeepScientist Windows atomic replacement issue was repaired only in the uncounted local source copy with focused transient-lock and cleanup tests. No missing counted cell was rerun. No v3 campaign has been created or launched, and the 30-problem evaluation split remains untouched. `campaign_status: not_launched`.

The action-binding implementation used RED/GREEN tests for canonical hashing, symbolic normalization, trace v2, package identity, both framework prompts, adapter preflight, frozen-output recomputation, and independent run auditing. The focused implementation set finished with `148 passed, 3 failed`; all three failures are the pre-existing Windows failures caused by hard-coded POSIX `venv/bin` paths. The complete repository suite finished with `501 passed, 13 failed`; the 13 failures exactly match the previously recorded Windows/POSIX platform-assumption set. The repository manifest check passed with `136` required paths. The wheel check passed with `306` packaged files, `39` required suffixes, and no missing suffixes. These are uncounted engineering results, not endpoint evidence.

## Action-binding v3 package and no-launch preflight

The opt-in v3 production package is at `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v4\external_symbolic_task`. It retains exactly `12` development and `30` evaluation definitions and the unchanged evidence fingerprint `d0c935569141d540b5653453f2580d23cc4ef0df51fad854fde4ec50d51bb98d`.

- Policy-source manifest contract: `egab.symbolic_policy_source_manifest.v3`; manifest SHA-256 `c274348cc211b3eb6285f6d1daa883590de7945dddff140278651fd15f6e77bb`.
- Decision-trace contract: `egab.decision_trace.v2`; schema SHA-256 `395ad27285bc44a454c7dedf3dfcad0f6ed8a2ed60cbe9c3ddba04cbfc9e9b9f`.
- Action-binding contract: `egab.action_binding.v1`; adapter `external_symbolic.strategy-row.v1`; source artifact `strategy.json`.
- Frozen artifact manifest: `245/245` unique declared files exactly cover the package files preceding the manifest; all hashes match and there are no missing or extra files. Manifest SHA-256: `b80a4281774557f28ba9fc52d420fabb756477d76dfac36f86e84b491cb3d949`.
- The public action-fingerprint helper passed all 12 development units. The unchanged starter rows intentionally share one action hash because their canonical fallback action payloads are identical and the task-local `formula_id` is excluded from the generic action identity.

The no-launch plan is `D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v3.json`, SHA-256 `024d881c5c86ae51e8a9a58945fb2a376be0b720d5942b952d03279d22dcbdce`. It contains exactly eight unique pilot jobs: two frameworks, `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF`, one repetition, and rounds 1 and 2. The package and all eight jobs agree on all benchmark, policy, policy-schema, trace-schema, and action-binding identities.

The command used `--dry-run`, not `--execute`. The matrix runner returns immediately after writing the plan, before execution configuration, campaign-state creation, framework launch, model invocation, or retry handling. The planned root `D:\My work\egab_runs\external_symbolic_policy_20260711\campaign_v3_unlaunched` does not exist, so it contains no campaign state, job workspace, status, framework session, counted metric, or submission artifact. `campaign_status: not_launched`. A counted v3 campaign requires a new explicit frozen experiment decision; the evaluation split remains untouched.

## V3 prelaunch decision

The frozen decision is `no_go / prepare_branch`, recorded at `D:\My work\egab_runs\external_symbolic_policy_20260711\frozen_v3_prelaunch_decision.json` with SHA-256 `1bc2b21f26eb0dc92ff198dc18db5375b066f703e7dde394589f48be86179043`.

V3 is not authorized as a new endpoint-effect experiment. Its `policy_ir.json`, `agent_brief.md`, `program.md`, starter strategy, reviewed memo, and evidence registry are byte-identical to v2. The only intervention-side addition is an audit-only action fingerprint and trace contract; it does not change the strategy, policy rule, or scorer and still does not establish semantic compatibility between a selected policy route and the submitted action. A changed endpoint would therefore not identify an improved EGAB treatment.

The verified v3 package remains reusable measurement infrastructure. The next valid route is an idea-stage design for the smallest general treatment that makes policy-route-to-action compatibility explicit and checkable while retaining independent action binding. Do not launch the eight-job v3 plan, the evaluation split, a partial matrix, or a selective replacement for the missing v2 cell. `campaign_status: not_launched`.

## Executable route-menu v4 engineering boundary

The v4 mechanism separates protocol controls from selectable routes and checks the selected route against adapter-owned opaque action tags from the frozen strategy. Controls are not selectable routes. The helper, framework preflight, frozen runner, and independent audit share the same public route-action contract; none may rewrite the strategy or trace, trigger another model call, or suppress a separately valid endpoint score.

Compatibility is a process metric and cannot replace endpoint evidence. A high compatibility rate with no positive AUC effect falsifies the mechanism. AgentSpec, VIGIL, and ContextCov are direct executable-rule precedents; EGAB's scoped contribution is evidence-provenanced scientific route control and matched-arm evaluation.

The v1-v4 packages and counted campaigns remain immutable. No v4 counted campaign has launched, no evaluation job has launched, and implementation completion authorizes only a separate go/no-go decision. `campaign_status: not_launched`.

The v4 focused engineering gate finished with `204 passed, 6 failed`. The six failures exactly match the recorded Windows/POSIX baseline: three project-context tests require `bash`, and three installable-CLI tests hard-code `venv/bin`. The complete repository suite finished with `544 passed, 13 failed`; the 13 failures are the same baseline set across installable CLI (3), Makefile (2), MLAgentBench patching (3), project context (3), and public clone mirror (2). The repository manifest passed with `139` required paths. The wheel check passed with `309` packaged files, `42` required suffixes, and no missing suffixes. These are uncounted engineering results, not endpoint evidence.

## Executable route-menu v4 package and no-launch preflight

The isolated v4 policy source compiled to `egab.policy_ir.v3` with exactly three selectable routes (`route-002`, `route-003`, and `route-004`) and two non-selectable controls. All route evidence IDs resolve and every constrained route uses `external_symbolic.strategy-tags.v1`.

The production package is `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v5\external_symbolic_task`. Its source manifest is `egab.symbolic_policy_source_manifest.v4`, with SHA-256 `e95ec7f88de30a5484d8fcb8f68ee0f1111ba1edf8c3990eeb6ca7c2797710d9`. The frozen artifact manifest contains `247/247` unique rows with no missing, extra, duplicate, or mismatched files; its SHA-256 is `f1a37df01dc55626cc43647670e3206b684a9f9e46fabee5ca95bad0b68be9a2`. The package retains 12 development and 30 evaluation problems and the unchanged evidence fingerprint `d0c935569141d540b5653453f2580d23cc4ef0df51fad854fde4ec50d51bb98d`.

The dry run is `D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v4.json`, SHA-256 `57e23910e290c0af24593932426029352fb9fa7f491aae204ff216516e61c366`. It contains exactly eight unique jobs across both frameworks, both counted arms, and rounds 1 and 2. The command used `--dry-run`, not `--execute`, and did not create `campaign_v4_unlaunched`.

Two one-shot verified-policy canaries are recorded under `D:\My work\egab_runs\external_symbolic_policy_20260711\v4_canary`. The canary manifest SHA-256 is `7e264e36c0f9a04360bc3764d9d8fd02067975fde16ed9a6b87ff1cad2103cad`. Both DeepScientist and AutoResearch finished `complete` with independent audit `ok`, decision trace `compliant`, action binding `bound`, route action `compatible`, model `gpt-5.4`, and explicit `medium` reasoning. Both preserved execution config SHA-256 `bc965531475e575464e5fce8858a734bda4670fd0ff60ad0108c1443adeb5ffc`. The manifest declares zero automatic retries and zero prompt repairs; filesystem audit found one framework command per canary and no retry markers.

These canaries are uncounted infrastructure checks with no matched free-text arm. Their endpoint files cannot contribute to treatment results, effect estimates, promotion gates, or paper claims. They also expose a practical limitation: the one-shot runs took approximately `339.90 s` and `517.28 s`, so a future counted screen remains materially expensive even though the mechanism is executable. No v4 counted development or evaluation campaign has launched. `campaign_status: not_launched`.
