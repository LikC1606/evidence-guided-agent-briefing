<!-- README_SYNC: source=a92e9101176daa0a876bd5aa8bfccf0032d6ca74; updated=2026-11-23 -->
<p align="center">English · <a href="./README.md">简体中文</a></p>

# EGAB · Evidence-Guided Agent Briefing

EGAB uses evidence from tool responses to advise an existing agent. The agent can share observations, check the evidence or ignore a suggestion, and decides what to do next and when to submit. [Research question](./research/evidence-guided-feedback.md) · [Benchmark selection](./research/evidence-feedback-benchmarks.md)

**Research update (2026-11-23).** `egab run --problem-prior` retrieves relevant passages from supplied manuals before the task and records predictions, observations and revisions for that problem. With `--problem-evidence-tool`, the agent can inspect the evidence on demand. [Usage and examples](./research/scientific-problem-prior.md). On the full AutomationBench suite, the original Qwen2.5-7B-Instruct agent and the agent with EGAB both passed **0/600 tasks**; mean partial credit was 1.40% and 1.22% respectively. [Full results](./paper/results/automationbench-7b-adviser-20261123.md). [ToolHop is the next evaluation](./research/decisions/0018-test-evidence-use-on-toolhop.md): does the agent use evidence from one call correctly in the next? We have no local ToolHop results yet.

**AppWorld.** With the same pagination instruction in both arms, adding page receipts increased Qwen3.5-27B's success count from 115/168 to 128/168 on Test Normal and from 204/417 to 226/417 on Test Challenge. It also increased API attempts. The agent chooses whether to read the next page. [Runner](./research/appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse) · [Demo](./docs/defense/README.md) · [Paired results](./paper/results/appworld-agent-pagination-instruction-20261120.md) · [Reproduction](./paper/acl-appworld/REPRODUCE.md)

[Integration guide](./docs/quickstart.md) · [System design](./docs/system.md) · [SQLite coverage contract](./docs/epistemic-coverage-contracts.md) · [Experiment archive](./experiments/README.md) · [Paper](./paper/README.md) · [Apache-2.0](./LICENSE)

[Research notes](./docs/RESEARCH_STATUS.md) · [Agent skill](./SKILL.md)

## Run the offline demos

You need Python 3.10 or later. The core collaboration interface uses the standard library. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
egab doctor
egab self-test
```

Three synthetic demos show the SQLite contract, how EGAB links reusable observations to sources, and how it compares ways of presenting that experience. They write into a fresh temporary directory and require no external model service. They do not measure performance on real tasks.

```bash
egab_demo_root=$(mktemp -d)
egab coverage-contract demo --out "$egab_demo_root/ecc"
egab operation-memory demo --out "$egab_demo_root/memory"
egab operation-study demo --out "$egab_demo_root/study"
```

MinerU and Docling are optional document parsers. Basic integration does not depend on them. See the [parser installation guide](./INSTALL.md).

## Connect EGAB to an existing agent

| Interface | Where it fits in the main loop |
| --- | --- |
| `start()` / `close()` | Scope a session to one task. |
| `observe()` | Record a completed action and an observation the agents can share. This never calls a model. |
| `chat()` / `brief()` | Ask an explicit question with `chat()`, or request advice before choosing the next action with `brief()`. A brief can be `None`. |
| `as_tool()` / `report()` | Register `ask_egab` in the existing tool list, or inspect consultations, deliveries, and budget records. |

EGAB can reread session evidence and perform bounded arithmetic. Point `knowledge` at a directory to add read-only file tools. EGAB does not inherit the main agent's environment tools. Source visibility, delivery, citation, and adoption are tracked separately. A citation is not proof that the advice is correct.

By default, all consultations on a task share 30 model calls and a 60-second deadline; each consultation can take up to 6 internal steps. The database adapter can retain narrow facts about the structure, formats, category samples, and declared relations the main agent shares. An environment revision invalidates old facts. Generic JSON observations do not automatically produce transferable experience. See [operation memory](./docs/operation-memory.md) and the [comparison protocol](./docs/operation-study.md).

### Python

Use an existing OpenAI-compatible service. Replace the example endpoint and model with your service settings and set `EGAB_API_KEY` only if it requires authentication. `chat()` calls the configured model.

```bash
export EGAB_BASE_URL=http://127.0.0.1:8000/v1
export EGAB_MODEL=local-model
```

```python
from egab import CollaborationConfig, EGAB, OpenAICompatibleModel

helper = EGAB(
    OpenAICompatibleModel.from_env(),
    config=CollaborationConfig(max_model_calls=30, max_requests=6),
)

with helper.start("Check a pagination response", environment_id="api") as session:
    session.observe(action="Read the response", observation={"items": [], "has_next": False})
    reply = session.chat("Does this response establish that there is no next page?")
    print(reply.message, reply.sources)
```

### JSONL subprocess

```bash
egab collaborate --max-requests 6
```

Use the same model configuration. Send one JSON record per line to stdin and receive one response per line. `close` ends the current task. The process exits at EOF. Pass `--knowledge` for a reference directory or `--out` to save events and reports in a new directory. See the [CLI reference](./docs/cli-reference.md) for the protocol.

```jsonl
{"op":"start","task":"Check a pagination response","environment_id":"api"}
{"op":"observe","action":"Read the response","observation":{"has_next":false}}
{"op":"chat","question":"What conclusion does this observation support?"}
{"op":"close"}
```

## Check queries and answers against SQLite receipts

`ECC v2.1` checks receipts observed in the current stage. It can intercept known duplicate queries or references to absent tables and columns before execution, and check whether an answer has enough query evidence before submission. The host still executes SQL and submits answers. See the [CLI and Python SDK](./docs/epistemic-coverage-contracts.md) for integration.

The [frozen evaluation](./paper/epistemic-coverage-contracts.md) covered 390 questions across 44 databases from CL-BENCH, Spider, and BIRD-SQL Mini-Dev. It paired each question with Qwen3-8B and Gemma-4-31B in reasoning mode, for 780 question-model pairs. ECC solved 575/780; native execution solved 491/780, execution gating 562/780, and an LLM verifier 557/780. ECC made 0 verifier calls; the LLM verifier baseline made 1,067. The [reproducible ledger](./paper/results/epistemic-coverage-contract-20261113.md) has the comparisons, statistical methods, and eight-arm ablation. The result is limited to the evaluated structured SQLite receipts.

Separate SQLite studies held execution checks fixed. When prices moved from dollars to cents, execution checks, generic review and targeted feedback solved 13/80, 38/80 and 59/80 cases respectively. All three solved 80/80 when units stayed the same. [Ten-database comparison](./paper/results/ecc-retry-control-20261118.md). The [semantic-migration pilot](./paper/results/ecc-semantic-migration-20261118.md) also reports extra query cost. When only identifiers changed and both arms shared the same evidence, execution checks solved 195/222 and adding ECC solved 190/222. [Matched-stage results](./paper/results/ecc-matched-stage-20261118.md). Changes in partitioning and broader transfer across databases remain open.

## Stand-alone collaboration experiments

Each study pins its model, code, budget, and tasks. The paper's compact experience condition and the stand-alone collaborator were evaluated separately. The studies have yet to establish a net improvement in task performance from adding the collaborator.

| Study | Recorded result | What it supports |
| --- | --- | --- |
| [ALFWorld instruction placement, 7B](./paper/results/notice-position-control-20261110.md) | 36 tasks; absent, front, and tail instructions succeeded on 22/36, 23/36, and 0/36 | Front outperformed tail by 63.89 percentage points; front versus absent gave `p=1`. |
| [ALFWorld replication, 14B](./paper/results/notice-position-replication-14b-20261111.md) | Same 36 tasks; success on 21/36, 22/36, and 2/36 | Front outperformed tail by 55.56 percentage points; front versus absent gave `p=1`. Five front-instruction episodes took no environment actions. |
| [ScienceWorld failure-recovery confirmation](./paper/failure-recovery-confirmatory.md) | 7 targets, 3 arms, 3 repeats; baseline, raw, and compact succeeded on 10/21, 13/21, and 16/21 | The primary target-level test gave `p=0.125` and the result was `not_supported`. Three compact failures paired with baseline successes. |
| [ScienceWorld 13-target follow-up](./experiments/README.md) | Baseline and EGAB succeeded on 22/39 and 25/39 | The primary test gave `p=0.461` and did not replicate a task benefit. |
| [ALFWorld revision 6 development pool](./docs/alfworld-collaboration-benchmark.md) | Baseline and EGAB succeeded on 22/30 and 0/30 | Several mechanisms changed together, so the regression cannot be attributed to one component. |
| [CL-BENCH database scope repair](./docs/database-experience-benchmark.md) | The frozen EGAB run succeeded on 9/40; the reused baseline on 4/40 | These results precede later individual task changes. The current code has no new full 40-task acceptance run. |

The two ALFWorld placement studies used the same tasks. They do not count as 72 independent tasks or establish generalization across model families. The [manuscript](./paper/manuscript.md) and [claim record](./paper/claim.md) retain the negative confirmatory result on procedural experience. The [experiment archive](./experiments/README.md) has frozen configurations, analyses, failures, costs, and available native receipts. Model weights, complete benchmark environments, and some large source materials are not shipped in Git.

See the [joint design review](./paper/collaborative-frontier-20261111.md), [five-direction screen](./paper/novelty-screen-20261111.md), and [second screening round](./paper/novelty-discovery-ten-r2-20261111.md) for the research directions and their evaluation criteria. The coverage contract moved on to the frozen SQLite evaluation above; the other directions are still being screened.

The [early research design](./docs/egab-action-knowledge-research-20261016.md) records the original hypotheses and measurements for the stand-alone collaborator.

## Develop and reproduce

The [repository map](./docs/repository-map.md) describes the CLI, collaboration loop, experiment tools, and archives. See the [contribution guide](./CONTRIBUTING.md) for development checks and the [history index](./history/README.md) for older interfaces and frozen records.

```bash
python -m pip install -r requirements-dev.txt
make docs
make self-test
make test
```

Before publishing a release, run `make release-check` to verify the package and its release manifest.

Both the SQLite coverage contract ledger and the instruction-placement analysis of 216 archived episodes can be recalculated offline. Code checks, synthetic demos, and recalculation support reproducibility and auditing; they do not replace full task evaluation.

```bash
python paper/analysis/epistemic_coverage_contract.py --check
python paper/analysis/alfworld_notice_position.py \
  --root artifacts/research-records --out paper/results --check
```

The source is licensed under [Apache-2.0](./LICENSE). Third-party materials retain their own licenses and data terms. See [CITATION.cff](./CITATION.cff) for citation details. When reporting a problem, include a reproducible input and a report with sensitive material removed.
