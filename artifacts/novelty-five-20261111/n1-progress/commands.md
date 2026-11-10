# Reproduction commands

All files in the original repository and historical campaigns were read-only.

Prepare and run the complete offline audit, selecting and freezing the diagnostic cases before model calls:

```bash
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n1-progress/probe.py prepare
```

Outputs: `raw/offline-rows.json` (216 episode rows), `raw/input-sha256.json` (all source receipt hashes), `raw/cases.json` (6 complete public prefixes), `plan.json`, `requests.json` (18 frozen raw model-generation requests), `result.json`.

Primary reading used this form, with source URLs recorded in `sources.md`:

```bash
env DEEP_RESEARCH_RUN_DIR=/home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n1-progress/literature DEEP_RESEARCH_SOURCE_POLICY=mixed uv run --with-requirements /home/lzh/.codex/skills/deep-research/requirements.txt /home/lzh/.codex/skills/deep-research/scripts/research.py read https://arxiv.org/html/2610.07335v1 --term 'fallback' --term 'value of information'
```

Real-model execution is centrally serialized by the root agent. It uses `requests.json` with pinned Qwen2.5-7B raw-completion inference, without a chat template or a native tool API. Resource commands and complete model output will be recorded by the root runner; no independent model service was started by N1.


Native first-step verification (completed, exit 0):

```bash
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/shared/run_lane.py n1-progress /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n1-progress/native_probe.py
```

This reconstructed all 18 initial states from the archived per-task gamefile hash, verified the normalized initial observation against the recorded prefix, executed the six native-syntax proposals exactly, and saved full public observations/admissible-command lists. It did not execute `ask` or `think` as household commands and did not substitute a host-selected fallback.

Real model output: `raw-model.json`; model runtime/source hashes are embedded by the shared runner. The root additionally records `shared/model-verification.json` (11 model files including all four weight shards match pinned metadata). The initial shared-runner setup failure occurred before any generation; the successful batch has exactly the frozen 18 request IDs and payloads.


Necessary simple-control follow-up (12/12 model calls completed; no new environment step):

```bash
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n1-progress/prepare_followup.py
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n1-progress/analyze_followup.py /home/lzh/workspace/outputs/research/egab-novelty-five-20261111/n1-progress/raw-model-followup.json
```

The shared root model runner executed `requests-followup.json` unchanged; complete output is `raw-model-followup.json`, process log `model-followup-run.log`. `prepare_followup.py` refuses to overwrite the frozen request file. Follow-up source requests, prior actual model output, plan and resulting requests have separate SHA256 identities.
