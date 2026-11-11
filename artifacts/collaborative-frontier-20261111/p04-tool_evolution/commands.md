# P04 executed CPU qualification

Reused the known disposable ALFWorld CPU runtime from A10; no GPU, install or model invocation. The executed container command:

```sh
docker run --rm --pull=never --name egab-p04-cpu-probe \
  --user 1001:1001 --network none --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,exec,size=2g \
  --cap-drop ALL --security-opt no-new-privileges \
  -e OMP_NUM_THREADS=2 -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONNOUSERSITE=1 \
  -e ALFWORLD_DATA=/home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022/data \
  -e XDG_CACHE_HOME=/tmp/cache \
  -v /home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022:/home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022:ro \
  -v /home/lzh/workspace/projects/agents/research/egab:/home/lzh/workspace/projects/agents/research/egab:ro \
  -v /home/lzh/workspace/outputs/research/egab-collaborative-frontier-20261111/p04-tool_evolution:/home/lzh/workspace/outputs/research/egab-collaborative-frontier-20261111/p04-tool_evolution:rw \
  --entrypoint /home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022/.runtime2/bin/python \
  vllm/vllm-openai@sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb \
  -B /home/lzh/workspace/outputs/research/egab-collaborative-frontier-20261111/p04-tool_evolution/native_probe.py \
  --fixture /home/lzh/workspace/outputs/research/egab-collaborative-frontier-20261111/p04-tool_evolution/frozen-cases.json \
  --pilot /home/lzh/workspace/outputs/research/egab-core-research-20261016/benchmark-selection-20261022 \
  --plan /home/lzh/workspace/projects/agents/research/egab/artifacts/notice-position-control-20261110/alfworld-notice-control-20261110-v3/plan.json \
  --output /home/lzh/workspace/outputs/research/egab-collaborative-frontier-20261111/p04-tool_evolution/native-result.json
```

Output: 7 unique native resets, 34 environment actions, every replayed prefix observation matches the archive. The alias state's three identical sequences reuse one result. No task continuation or treatment success was measured.

The runner takes explicit paths and does not need the discovery cache. Reproduction needs the pinned runtime, original public game files and plan, which are external inputs; the fixture stores the selected public prefixes. This is not a standalone fresh-machine environment bundle.
