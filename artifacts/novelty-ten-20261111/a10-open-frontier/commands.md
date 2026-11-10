# Executed probe commands and environment

Log-only audit:

```bash
/usr/bin/python3 -I /home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a10-open-frontier/probe.py
```

Native CPU probe: reused the exact pinned image/runtime from the prior EGAB CPU launcher.
The command below was run once with `probe.py --native`, then once with
`probe-state-baseline.py` (without `--native`, because it always performs its one needed native sequence).
The stronger control reuses identical previously executed sequences from raw-result.json.

```bash
docker run --rm --pull=never --name egab-a10-cpu-probe \
  --user 1001:1001 --network none --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,exec,size=2g \
  --cap-drop ALL --security-opt no-new-privileges \
  -e OMP_NUM_THREADS=2 -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONNOUSERSITE=1 \
  -e ALFWORLD_DATA=/home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022/data \
  -e XDG_CACHE_HOME=/tmp/cache \
  -v /home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022:/home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022:ro \
  -v /home/lzh/workspace/projects/agents/research/egab:/home/lzh/workspace/projects/agents/research/egab:ro \
  -v /home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a10-open-frontier:/home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a10-open-frontier:rw \
  --entrypoint /home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022/.runtime2/bin/python \
  vllm/vllm-openai@sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb \
  -B /home/lzh/workspace/outputs/research/egab-discovery-ten-20261111/a10-open-frontier/probe.py --native
```

No GPU flag, package install, model call, or network inside probe containers.
The first native command attempt omitted `--user 1001:1001` and failed writing the already frozen lane file, before environment construction.
The host runtime import attempt failed on missing numpy; no dependency was changed.
See probe-errors.json for those failures and the two blocked OpenReview reads.

Research used the specified deep-research CLI with this lane as DEEP_RESEARCH_RUN_DIR and source policy mixed.
Five discovery searches and seven online read attempts are recorded in .deep-research; the final two reads are challenge pages, not methods.
Four distinct original paper full texts were obtained (AgentRR, Skill-Pro, MemP, SkillEvolBench).
