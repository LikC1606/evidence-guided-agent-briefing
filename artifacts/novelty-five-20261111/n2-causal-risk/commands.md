# Executed commands

Read original sources (each run saved stdout JSON under `raw/*-read.json`):

```bash
env DEEP_RESEARCH_RUN_DIR=/home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n2-causal-risk DEEP_RESEARCH_SOURCE_POLICY=mixed uv run --with-requirements /home/lzh/.codex/skills/deep-research/requirements.txt /home/lzh/.codex/skills/deep-research/scripts/research.py read https://arxiv.org/html/2610.02070v1 --term propensity --term randomized --term utility
env DEEP_RESEARCH_RUN_DIR=/home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n2-causal-risk DEEP_RESEARCH_SOURCE_POLICY=mixed uv run --with-requirements /home/lzh/.codex/skills/deep-research/requirements.txt /home/lzh/.codex/skills/deep-research/scripts/research.py read https://arxiv.org/html/2610.07335v1 --term entropy --term 'value of information' --term cost
env DEEP_RESEARCH_RUN_DIR=/home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n2-causal-risk DEEP_RESEARCH_SOURCE_POLICY=mixed uv run --with-requirements /home/lzh/.codex/skills/deep-research/requirements.txt /home/lzh/.codex/skills/deep-research/scripts/research.py read https://arxiv.org/html/2602.03338 --term intervention --term failure --term prevention
```

Read-only full-receipt audit, 144 formal front/absent receipts:

```bash
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n2-causal-risk/probe.py --out /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n2-causal-risk/result.json
```

Native CPU reset/replay, 6 cases × 2 independent environment instances:

```bash
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/shared/run_lane.py n2-causal-risk /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n2-causal-risk/native_probe.py
```

The pinned parent-provided launcher uses a network-disabled disposable container, read-only environment/data/repository, and only this lane writable. No GPU flag; no model calls. `raw/native-cases-frozen.json` is written before environment construction. First execution compared raw TextWorld introductory text with the historical actor-cleaned initial observation; that comparison was incorrect (0/6 full archive matches despite 6/6 matching checkpoint pairs). The v1 output is retained in `raw/native-result-v1-raw-initial.json`. The revised run applies exactly the historical runner's `"\n".join(raw.split("\n\n")[1:])` initial-observation presentation, preserving raw text too. No action, case, outcome criterion or environment configuration was tuned.
