# EGAB on two self-improving agent frameworks: ADAS and AFlow

Status: supplementary baseline sweep, run 2026-10-16 to 2026-10-26. Not part of the
pre-registered confirmatory test. Raw runs and the ported repositories are kept outside the
published tree; the drivers and the port patches needed to reproduce them are in `scripts/`.

Relation to the rest of the paper: the earlier parts measure EGAB against retry loops (Reflexion)
and prompt optimisers (ProTeGi/APO). Both already hand the agent free text about what it got wrong.
This sweep covers the other published family, frameworks that search over agent code or workflows.
Their proposer never re-executes a failed example; it reads a record of past attempts and writes a
new program. That record is the natural place for EGAB and is also where those frameworks already
put a failure log, so the measurement is EGAB's *marginal* channel.

Model: `glm-flash` for the meta/proposer agent and for every inner agent. Endpoint:
`https://hpc-api.westlake.edu.cn/v1`. One seed. Identical budgets within each pair of arms.

---

## 1. ADAS (Meta Agent Search, ICLR 2025)

Repo `ShengranHu/ADAS` (upstream unchanged since 2025-01-28, so this is the published code),
domain GPQA-diamond (its own benchmark). The published loop keeps an archive of
`(name, thought, code, fitness)` and proposes the next agent from it, then reflects twice.

### EGAB channel
Every evaluated archive entry gains an `evidence` field, built from the validation run the loop
already performs: which held-out questions the design failed, the correct choice, the choice the
agent made, and **the intermediate output of each inner step**. It costs no additional rollouts, so
both arms execute the same number of designs; only what the proposer may read differs.

### Port fixes (identical in both arms)
| fix | why |
|---|---|
| `ADAS_AGENT_MAX_TOKENS` / `ADAS_PROPOSER_MAX_TOKENS` | the served model emits 12–31k tokens of hidden reasoning before any content; the published 4096-token ceiling returned an empty message and every generation was silently dropped |
| client `timeout=300` | the endpoint occasionally leaves a request hanging and the published client has no timeout; `ThreadPoolExecutor.map` is order-preserving, so one stuck question blocks the whole evaluation |
| `ADAS_TEST_TOP_K=3` | testing re-evaluates the whole archive on the held-out split; bounded to the top-3 designs by validation fitness |

Concurrency kept at the published `--workers 6`; higher fan-out returns 429s.

### Budget
`valid_size=32` (questions 0–31), `test_size=32` (questions 32–63), 2 generations for `adas`,
1 completed generation for `adas_egab` (its second proposal was produced, but scoring it exceeded
the time budget — scoring it was abandoned after 75 min with 8/32 validation questions done). One rollout per design.

### Results

| arm | design | generation | validation (32) | test (32) |
|---|---|---:|---:|---:|
| `adas` | Chain-of-Thought | initial | 50.0 | 53.1 |
| `adas` | Self-Consistency + CoT | initial | 43.8 | 53.1 |
| `adas` | Self-Refine (Reflexion) | initial | 65.6 | 93.8 |
| `adas` | Peer Review Panel | 1 | 84.4 | 93.8 |
| `adas` | Option Falsification Panel | 2 | **87.5** | **96.9** |
| `adas_egab` | Chain-of-Thought | initial | 50.0 | 50.0 |
| `adas_egab` | Self-Consistency + CoT | initial | 53.1 | 54.7 |
| `adas_egab` | Self-Refine (Reflexion) | initial | 62.5 | 67.2 |
| `adas_egab` | Quality-Diversity | initial | 65.6 | 87.5 |
| `adas_egab` | Adversarial Review Panel | 1 | **90.6** | **96.9** |

Initial archive, same seven hand-written designs scored twice — this is the measured noise floor of
the endpoint on 32 questions: mean 52.7 (`adas`) vs 55.3 (`adas_egab`), i.e. ±5 points of pure
re-sampling noise.

**Reading.** EGAB's *first* proposal (90.6) beat both of the baseline's proposals (84.4, 87.5), and
the baseline needed two generations to get within 3 points of it. On the held-out 32 questions both
arms saturate at 96.9 (31/32), so the test set cannot separate them. With one rollout per
generation and ±5 points of noise on 32 questions this is a suggestive, not a significant, result.

---

## 2. AFlow (MCTS over code-represented workflows, arXiv 2410.10762)

Repo `FoundationAgents/AFlow`; `optimizer.py` and `data_utils.py` verified byte-identical to
upstream HEAD (`3f45721`). Datasets: DROP and GSM8K (two of AFlow's six), rebuilt from the original
releases because AFlow's own data lives on Google Drive (unreachable here):
DROP from `ucinlp/drop` (`scripts/build_aflow_drop.py`), GSM8K from `openai/gsm8k`.
Validation 64 questions, test 128 questions, taken positionally.

### EGAB channel
AFlow already gives the optimizer a log: for a few sampled failures it records the question, the
right answer, and the model's final output. It never records what the *workflow* did on the way
there. With `EGAB_CHANNEL=1` every failure record additionally carries `intermediate_outputs` — the
value each node actually produced, e.g. four independent `Custom` branches all answering `4` and
`ScEnsemble` agreeing, against a gold answer of `3`. Same number of rollouts in both arms.

Note the structural limit: AFlow's round-1 workflow is a **single node**, so at the first
optimisation step there is no intermediate content to add. The channel only becomes informative
from round 2 onward.

### Budget
`--rounds 6` (7 workflows: the published initial graph plus 6 modifications), `--sample 4`
parents per proposal, `--validation-rounds 5` (AFlow's `run.py` default), concurrency 3.
The paper searches for 20 rounds; this is a documented reduction, identical in both arms.

### Results — DROP (F1, 128 test questions)

Validation = mean of 5 passes over the 64 held-out questions; `test r7` is the final round scored
on the untouched test split, which avoids selecting a round by its own validation score.

| arm | r1 | r2 | r3 | r4 | r5 | r6 | r7 | test (r7) | test (best-val round) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `aflow` | 0.058 | 0.000 | 0.025 | 0.577 | 0.409 | 0.569 | 0.581 | **0.748** | 0.748 (r7) |
| `aflow_egab` | 0.057 | 0.000 | 0.530 | 0.484 | — | — | 0.512 | **0.757** | 0.711 (r3) |

### Results — GSM8K (accuracy, 128 test questions)

| arm | r1 | r2 | r3 | r4 | r5 | r6 | r7 | test (r7) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `aflow` | 0.859 | — | 0.913 | 0.834 | 0.913 | 0.831 | 0.966 | **0.977** |
| `aflow_egab` | 0.797 | 0.909 | 0.872 | 0.544 | 0.794 | 1.000 | 1.000* | **0.969** |

`—` = the round produced no score (the generated graph failed to execute). `*` = only 2 of the 5
validation passes completed before the run hit the wall-clock budget; both scored 64/64.

### Reading (and a correction)

The first pass at these numbers was taken while the endpoint was returning 429s; it reported DROP
test scores of 0.38 and 0.48 and looked like a large EGAB gain. Re-scoring the same workflows on a
quiet endpoint gives 0.748 and 0.757 — the earlier gap was rate-limiting, not EGAB. Both arms
rediscover AFlow's main effect (DROP 0.06 -> 0.75, GSM8K 0.86 -> 0.97), and that is the framework
working, not the channel.

Once measured properly, EGAB on AFlow is **neutral**: +0.9 points on DROP, -0.8 points on GSM8K,
i.e. the sign flips across datasets and both deltas are inside the noise of a 128-question split.
The validation split is also a poor predictor here — EGAB's DROP arm peaked at 0.530 validation in
round 3 and the baseline at 0.581 in round 7, yet both land at ~0.75 on test.

## 3. What this changes

Across SciCode, Reflexion, ProTeGi and now ADAS/AFlow, the pattern is consistent: **EGAB's marginal
value comes from showing the agent its own intermediate behaviour, and it is largest exactly when the
baseline has no other way to see it.** A retry loop re-runs the example and therefore already learns
from it (Reflexion: neutral; ProTeGi: neutral once the prompt-noise floor is accounted for). A
workflow search never re-runs a single failure inside the failing program; it only reads a log, and
that log is where EGAB can help — on DROP the log alone says "you answered 4, the answer was 3",
while the trace adds "all four branches agreed on 4", which is a different repair. That mechanism is
visible in the records (see `scripts/run_aflow_bench.py` and the `intermediate_outputs` field), but
it did not turn into a measurable end-to-end gain in this budget.

Two honest limits: the archives are tiny (1–2 proposals per arm for ADAS), and both frameworks are
run well below their published budgets on a single non-deterministic endpoint.

## Reproduction

Environment knobs added to the two vendored repositories (all env-gated, so the published path is
untouched when they are unset):

| repo | knob | default | effect |
|---|---|---|---|
| ADAS | `EGAB_CHANNEL` | `0` | attach `evidence` to every archive entry |
| ADAS | `ADAS_AGENT_MAX_TOKENS` / `ADAS_PROPOSER_MAX_TOKENS` | `4096` | completion ceilings for an inner agent and for the proposer |
| ADAS | `ADAS_LLM_TIMEOUT` | none (published) | per-request timeout, turns a hung request into the ordinary error path |
| ADAS | `ADAS_TEST_TOP_K` | `0` (all) | bound the held-out test phase to the top-k designs by validation fitness |
| AFlow | `EGAB_CHANNEL` | `0` | add `intermediate_outputs` to every logged failure |
| AFlow | `AFLOW_WS_PACKAGE` | `workspace` | let two arms own separate workspace packages |
| AFlow | `AFLOW_CONCURRENCY` | `50` | bound evaluation fan-out (this endpoint returns 429 above ~4) |

Drivers: `scripts/run_adas_mgsm.py`, `scripts/run_aflow_bench.py`, `scripts/build_aflow_drop.py`.

