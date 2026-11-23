# Reproduce the AppWorld experiments

Extract the software and evidence archives into the same directory.
The combined supplement can also be extracted on its own. Run these
commands in Bash from the resulting `appworld-pagination` directory.
The primary experiment compares a pagination instruction, the same
instruction with query history, and the full receipt with successor
indices. All three arms replay a common Guided ReAct prefix and use the
original AppWorld evaluator. The run matrix covers Dev (57 tasks), Test
Normal (168), and Test Challenge (417).

## Check the paper's aggregates offline

The paired summaries group scenarios by the numbers of tasks solved by
both arms, by only one arm, or by neither. The reader recomputes task and
scenario completion, paired wins and losses, and exact percentile
intervals over scenario resamples. It also shows the archived intervals
from the 10,000 resamples used in the paper. The exact calculation uses
the histogram, while the archived calculation sampled ordered scenario
outcomes. The reader also checks how the exact task completion interval
changes when each scenario is omitted in turn. These commands need only
Python 3.11 and the supplement.

```bash
sha256sum --check SHA256SUMS
python3.11 -I -S -B tests/smoke.py
for aw_pairs in aggregate/paired/*.json; do
  python3.11 -I -S -B paper/analysis/appworld_aggregate_pairs.py summarize "$aw_pairs"
done
python3.11 -I -S -B paper/acl-appworld/report_runtime.py aggregate/runtime.json
```

The runtime report covers the live action recovery and successor index
comparisons and the fixed actor cache replay. It recomputes task and
scenario outcomes and exact paired scenario intervals from count
histograms. It also reconciles cache hits with saved native dispatches
and joins the Qwen3.5-9B live control to the replay of the exact recovered
trajectories by results hashes. For the runtime comparisons the report
also reconstructs the paper's bootstrap intervals from histograms of
the 10,000 sampled differences. The histograms omit scenario identifiers,
scenario order, and individual resampled groups.

The checkpoint effect figure uses the same anonymous pair counts and
the recorded scenario bootstrap intervals. With Matplotlib installed,
render it from the extracted package.

```bash
python3.11 paper/analysis/appworld_model_effect_figure.py aggregate/paired checkpoint-effects.pdf
```

## Prepare AppWorld

Use Linux x86-64, Python 3.11, and Docker. Use a fresh experiment root. The
pinned AppWorld wheel downloads the official 0.1.0 data bundle by default.
The runner gives each actor a networkless container with the task's initial
state and grades its saved final state in a separate host process. Follow
the benchmark's rules for held-out tasks and use the test splits only for
aggregate scoring. The historical engine is a private image. The commands
below build an equivalent engine from the pinned AppWorld wheel and
dependencies. This image passed a native Dev smoke run.
[AppWorld installation and evaluation](https://github.com/StonyBrookNLP/appworld/blob/42b5bcf3cd334fee33f0c37c02070a9f5807add5/README.md#-installation) ·
[AppWorld test rules](https://github.com/StonyBrookNLP/appworld/blob/42b5bcf3cd334fee33f0c37c02070a9f5807add5/README.md#-agent-development-restrictions)

```bash
set -euo pipefail
AW_CODE="$PWD"
AW_ROOT="${AW_ROOT:-$PWD/.appworld-repro}"
mkdir -p "$AW_ROOT"
AW_ROOT=$(cd "$AW_ROOT" && pwd -P)
python3.11 -m venv "$AW_ROOT/.venv"
AW_PY="$AW_ROOT/.venv/bin/python"
"$AW_PY" -m pip install -r "$AW_CODE/frozen/requirements-appworld-engine.txt" 'Jinja2==3.1.6'
"$AW_PY" -m pip check
APPWORLD_CACHE="$AW_ROOT/cache" "$AW_PY" -m appworld.cli install
"$AW_PY" -m appworld.cli download data --root "$AW_ROOT"

AW_PROMPT="$AW_ROOT/react-prompt.txt"
curl --fail --location --output "$AW_PROMPT" \
  https://raw.githubusercontent.com/StonyBrookNLP/appworld/42b5bcf3cd334fee33f0c37c02070a9f5807add5/experiments/prompts/react_code_agent/instructions.txt
(
  cd "$AW_ROOT"
  test "$(cat data/version.txt)" = 0.1.0
  sha256sum --check <<'SUMS'
c41f7852217d46586047a38f68e88b827cb9dcbe624e9651f9db8301547a534b  react-prompt.txt
9fa976589300ea8905708257144d801d1604b06d85fb0181e381df8a3ba85001  data/datasets/dev.txt
c3af41497b6f2f0860a2ff8c09b335dca527e2cf48e59b4aabdb301b6b68db8f  data/datasets/test_normal.txt
3c32b481042ac97f7d3477d53f5d196245c885c438d652944edc8a9a28e0f028  data/datasets/test_challenge.txt
SUMS
)

docker build --tag appworld-repro:0.1.3-post1 --file - \
  "$AW_ROOT/.venv/lib/python3.11/site-packages" <<'DOCKERFILE'
FROM python:3.11-slim-bookworm@sha256:528257d48c1da0dcecc2e725d1ae34498d60c965f1241e39cd6a85a8859bdf84
COPY . /opt/appworld
ENV PYTHONPATH=/opt/appworld PYTHONDONTWRITEBYTECODE=1
DOCKERFILE
AW_IMAGE=$(docker image inspect appworld-repro:0.1.3-post1 --format '{{.Id}}')
```

Build the exact runtime runner copies from the bundled templates. The
helper reads the short membership response strings from the official
local installation and checks each reconstructed file against the
archived SHA-256 digest. The offline statistics above run directly
from the aggregate evidence.

```bash
AW_RUNTIME_CODE="$AW_ROOT/materialized-runtime"
"$AW_PY" -B paper/acl-appworld/materialize_runtime.py --out "$AW_RUNTIME_CODE"
```

## Serve the checkpoints

The endpoint accepts `POST /v1/chat/completions` with `seed`, `max_tokens`,
`temperature`, and `chat_template_kwargs.enable_thinking`. It returns the
configured model name, the generated message, and input/output token usage.
The runner sends temperature zero, seed 42, and thinking disabled. The
recorded runs used vLLM 0.25.0, BF16, a 32,768-token context, eager
execution, and prefix caching on NVIDIA H200 GPUs. Each server loads one
unsharded replica. Set `QWEN_WEIGHTS` and `GEMMA_WEIGHTS` to absolute local
paths for the checkpoint revisions below. The commands use one GPU per
service and default to GPU 0. On a single GPU, serve the checkpoints in
sequence and leave `AW_GEMMA_SECOND_API` unset. Set `QWEN_GPU` or
`GEMMA_GPU` if the default device index does not match your host.
[Qwen3.5-27B revision](https://huggingface.co/Qwen/Qwen3.5-27B/tree/fc05daec18b0a78c049392ed2e771dde82bdf654) ·
[Gemma 4 31B IT revision](https://huggingface.co/google/gemma-4-31B-it/tree/842da3794eaa0b77d5f08bae87a17459d91ff475) ·
[vLLM serving interface](https://docs.vllm.ai/en/latest/serving/openai_compatible_server/)

```bash
AW_VLLM=vllm/vllm-openai@sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb
docker run --rm --network host --ipc host --gpus "device=${QWEN_GPU:-0}" \
  --mount "type=bind,source=$QWEN_WEIGHTS,target=/model,readonly" \
  "$AW_VLLM" /model --served-model-name qwen3.5-27b \
  --host 127.0.0.1 --port 18783 --dtype bfloat16 --max-model-len 32768 \
  --max-num-seqs 48 --gpu-memory-utilization 0.84 --enforce-eager \
  --enable-prefix-caching --mamba-cache-mode align
```

```bash
AW_VLLM=vllm/vllm-openai@sha256:fc56161ee42a011aeee78b65d0a81b6683c7d04402fd40503d14d4d6c98f07cb
docker run --rm --network host --ipc host --gpus "device=${GEMMA_GPU:-0}" \
  --mount "type=bind,source=$GEMMA_WEIGHTS,target=/model,readonly" \
  "$AW_VLLM" /model --served-model-name gemma-4-31b-it \
  --host 127.0.0.1 --port 18794 --dtype bfloat16 --max-model-len 32768 \
  --max-num-seqs 16 --gpu-memory-utilization 0.84 --enforce-eager \
  --enable-prefix-caching
```

The model weights are available under Apache 2.0. The supplement uses the
models for text inference and links to the revisions above.
[Qwen terms](https://huggingface.co/Qwen/Qwen3.5-27B/tree/fc05daec18b0a78c049392ed2e771dde82bdf654) ·
[Gemma 4 terms](https://ai.google.dev/gemma/apache_2)

The fresh run below uses one Qwen server and 24 workers. The historical
Guided ReAct prefixes came from the selective-review runner, with 28
workers on Dev. The earlier held-out selective campaign used up to
42 workers per Qwen replica across two replicas. The held-out
instruction, history, and receipt arms each used 24 workers. The Dev
history arm used six. Gemma Dev and Normal used 16 workers and resumed
transport timeouts with four workers. Gemma Challenge started with one
replica and switched to two identical H200 replicas with 16 workers
each. Tasks that had started kept their original replica. All three arms
for a task shared its assigned replica. Serving schedules can change
continuations even at temperature zero. The historical audits use the
saved replies and verify their common prefixes.

## Run the primary comparison

Use the supplied frozen runner for the runs and their audit. The
command below generates a fresh Guided ReAct reference for each split.
The two selective arms use that split's reference through the first
eligible proposal. Keep all attempts within the same 800-call episode
budget. The actor has up to 30 model turns, 1,536 output tokens per turn,
and 200 native calls per cell.

```bash
AW_DRIVER="$AW_CODE/frozen/qwen-pagination-instruction.py"
AW_MODEL=qwen3.5-27b
AW_API=http://127.0.0.1:18783/v1
AW_JOBS=24
AW_RUNS="$AW_ROOT/runs"
run_arm() {
  local out="$1" attempt
  shift
  attempt="$out.attempt"
  if [[ -e "$out" || -L "$out" || -e "$attempt" ]]; then
    printf 'Choose a fresh run directory for %s\n' "$out" >&2
    return 1
  fi
  if "$AW_PY" "$AW_DRIVER" --root "$AW_ROOT" --prompt "$AW_PROMPT" \
      --image "$AW_IMAGE" --model "$AW_MODEL" --api-base "$AW_API" \
      --jobs "$AW_JOBS" --seed 42 --steps 30 --apis 800 --step-apis 200 \
      --output-tokens 1536 --out "$attempt" "$@"; then
    ln -s "$attempt" "$out"
  elif [[ -s "$attempt/results.json" ]]; then
    "$AW_PY" scripts/resume_appworld_run.py --source "$attempt" \
      --driver "$AW_DRIVER" --out "$out" --jobs 4 --timeout 1200
  else
    return 1
  fi
}

for aw_split in dev test_normal test_challenge; do
  aw_run="$AW_RUNS/pagination-instruction/$aw_split"
  run_arm "$aw_run/guided" --split "$aw_split" --guided --mode react
  for aw_mode in commit-page-check commit-page-check-receipt; do
    run_arm "$aw_run/$aw_mode" --split "$aw_split" --guided --mode "$aw_mode" --review-on-page-gap \
      --reference "$aw_run/guided"
  done
  "$AW_PY" paper/analysis/appworld_cross_model_results.py \
    --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" \
    --pagination-instruction --out "$aw_run/audit.json"
done
```

The audit checks the official split, one native grade per task, identical
first checkpoints, and recomputed review messages. It reports task and
scenario completion, paired scenario bootstrap intervals, cross-app
results, model calls, tokens, and API attempts. The Dev report also counts
successful reads of the exact listed successors before the next write or
submission. The scope-history arm shows the same history as the full
receipt and omits the computed successor indices.

The recovery command preserves successful episodes and replays the
recorded prefix for an inference timeout or context rejection. When
vLLM rejects a request for exceeding the context window, the runner
drops the oldest action and observation pairs until the request fits.
The initial prompt, newest pair, and output budget stay in the request.

```bash
AW_HISTORY_DRIVER="$AW_CODE/frozen/qwen-page-history-dev.py"
for aw_split in dev test_normal test_challenge; do
  aw_run="$AW_RUNS/pagination-instruction/$aw_split"
  aw_jobs=24
  if [[ "$aw_split" == dev ]]; then aw_jobs=6; fi
  AW_DRIVER="$AW_HISTORY_DRIVER" AW_JOBS="$aw_jobs" \
    run_arm "$aw_run/commit-page-check-history" --split "$aw_split" --guided \
      --mode commit-page-check-history --review-on-page-gap --reference "$aw_run/guided"
  "$AW_PY" paper/analysis/appworld_cross_model_results.py \
    --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" \
    --pagination-instruction --page-history-driver "$AW_HISTORY_DRIVER" \
    --out "$aw_run/audit-with-history.json"
done
```

Each arm keeps its first attempt. If it finishes with transport timeouts,
the recovery script reexecutes each unfinished episode from its initial
state and checks the saved prefix before resuming inference. It accepts
only recorded timeout failures and keeps the original successful outputs
linked into the final arm directory.

## Repeat the matched comparison with small Qwen checkpoints

Use the four pinned [small-model checkpoints](../../research/appworld-small-qwen.md)
and keep each model's Guided ReAct run as the reference for its three review arms.
The small-model runs use 24 workers for every arm, including Dev. They use
the same BF16 service settings as the 27B run, with these memory fractions.
The Mamba cache alignment option applies to Qwen3.5. In the recorded
campaign, 2B and 9B shared one H200, and 4B and Qwen3-8B shared the other.

| Service alias | Weight source | GPU memory fraction |
| --- | --- | ---: |
| `qwen3.5-2b` | [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B/tree/15852e8c16360a2fea060d615a32b45270f8a8fc) | 0.12 |
| `qwen3.5-4b` | [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B/tree/851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a) | 0.26 |
| `qwen3.5-9b` | [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B/tree/c202236235762e1c871ad0ccb60c8ee5ba337b9a) | 0.44 |
| `qwen3-8b` | [Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B/tree/b968826d9c46dd6066d109eabc6255188de91218) | 0.38 |

For each row, start a server using the Qwen command above. Replace the
weights path, served model name, port, and GPU memory fraction. Omit
`--mamba-cache-mode align` for Qwen3-8B. Set `AW_SMALL_MODEL` and
`AW_SMALL_API` to the corresponding alias and service URL including `/v1`.
From the supplement root, run the following with the existing `run_arm`
function and environment setup.

```bash
(
  AW_SMALL_DRIVERS="${AW_SMALL_DRIVERS:-$AW_CODE/frozen}"
  AW_DRIVER="$AW_SMALL_DRIVERS/qwen-pagination-instruction.py"
  AW_HISTORY_DRIVER="$AW_SMALL_DRIVERS/qwen-page-history-dev.py"
  AW_MODEL="${AW_SMALL_MODEL:?Set the model alias from the table}"
  AW_API="${AW_SMALL_API:?Set the model URL ending in /v1}"
  AW_JOBS=24
  for aw_split in dev test_normal test_challenge; do
    if [[ "$AW_MODEL" == ministral-3-8b-instruct-2512 ]]; then
      case "$aw_split" in
        dev) AW_JOBS=24 ;;
        test_normal) AW_JOBS=8 ;;
        test_challenge) AW_JOBS=16 ;;
      esac
    fi
    aw_run="$AW_ROOT/runs/small-qwen/$AW_MODEL/$aw_split"
    run_arm "$aw_run/guided" --split "$aw_split" --guided --mode react
    for aw_mode in commit-page-check commit-page-check-history commit-page-check-receipt; do
      aw_arm_driver="$AW_DRIVER"
      if [[ "$aw_mode" == commit-page-check-history ]]; then
        aw_arm_driver="$AW_HISTORY_DRIVER"
      fi
      AW_DRIVER="$aw_arm_driver" run_arm "$aw_run/$aw_mode" --split "$aw_split" \
        --guided --mode "$aw_mode" --review-on-page-gap --reference "$aw_run/guided"
    done
    "$AW_PY" paper/analysis/appworld_cross_model_results.py \
      --data "$AW_ROOT/data" --driver "$AW_DRIVER" --page-history-driver "$AW_HISTORY_DRIVER" \
      --pagination-instruction --run "$aw_run" --out "$aw_run/audit.json"
  done
)
```

The audit reports first checkpoint counts, native grades, model tokens,
API attempts, cross-app completion, and Dev follow-up. The archived
`aggregate/small-qwen/` files contain the 12 model and split audits.
The small-model files under `aggregate/paired/` give both held-out
contrasts and can be checked with the offline reader above.

The Dev repetition count uses each stored 2B Guided ReAct trajectory.
For each episode, group turns with a Python error by their stripped
code cell and final observation line. Count the episode if one group
has at least 15 turns. Count successful API responses using the
recorded 2xx status codes. The archive gives the totals and the audited
Guided ReAct result hash.

### Follow-up GET attempts on Dev

Run the Dev command for the primary Qwen comparison with its
`--page-history-driver` and add `--dev-read-ranks` to the
`appworld_cross_model_results.py` audit. For the 4B and 9B continuations
with action recovery, run the matched review experiment on Dev and add
the same flag to `paper/analysis/appworld_matched_page_review.py`. Use
the same frozen drivers and original Dev runs as in the paired audits.

The anonymous frequencies are in `aggregate/dev-first-read.json`.
For a model and arm, sum the positive ranks up to the reported GET
limit in either the `exact` or `position` histogram. Rank zero means
the episode never matched within the observation window. All ranks
sum to the number of matched review checkpoints for that model.

### Additional open instruction checkpoints

Use the same complete split loop for the checkpoints below. Serve each
in BF16 with the vLLM image, 32,768-token context, eager execution,
prefix caching, and 48 sequences. Use the model alias as the served
name and omit Mamba cache alignment. The archive includes all twelve
split audits and sixteen paired comparisons for the two test splits.

| Service alias | Pinned weights | Historical vLLM memory fraction |
| --- | --- | ---: |
| `qwen2.5-7b-instruct` | [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/tree/a09a35458c702b33eeacc393d103063234e8bc28) | 0.42 |
| `qwen3-4b-instruct-2507` | [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554) | 0.42 |
| `gemma-4-e4b-it` | [Gemma 4 E4B IT](https://huggingface.co/google/gemma-4-E4B-it/tree/4ecc2ba63bcac23ba4a767fc87025b1450f84c9c) | 0.38, then 0.26 |
| `ministral-3-8b-instruct-2512` | [Ministral 3 8B Instruct BF16](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512-BF16/tree/f6fae9795746f63c9be8344932f01275f3c63734) | 0.22, then 0.29, then 0.46 |

For Ministral, set `AW_SMALL_DRIVERS="$AW_CODE/frozen/ministral"` before
running the loop. Both frozen copies use the native model template.
Add `--config-format hf --tokenizer-mode mistral --load-format safetensors
--language-model-only` to the server command. The recorded Challenge run
used two identically configured replicas for the continuations after
Guided ReAct, keeping the three review arms of each task on one replica.
To reproduce this schedule, generate `AW_GUIDED` with sixteen workers
and the frozen Ministral instruction driver as above. Set `AW_RUN` to
a fresh output directory and `AW_SECOND_API` to a second service
with the same checkpoint and settings.

```bash
AW_DRIVER="$AW_CODE/frozen/ministral/qwen-pagination-instruction.py"
AW_HISTORY_DRIVER="$AW_CODE/frozen/ministral/qwen-page-history-dev.py"
"$AW_PY" scripts/continue_appworld_replica_run.py \
  --source "$AW_GUIDED" --driver "$AW_DRIVER" --page-history-driver "$AW_HISTORY_DRIVER" \
  --out "$AW_RUN" --pagination-instruction --jobs 16 --timeout 1200 \
  --endpoint "$AW_SMALL_API" --endpoint "$AW_SECOND_API"
"$AW_PY" paper/analysis/appworld_cross_model_results.py --data "$AW_ROOT/data" \
  --driver "$AW_DRIVER" --page-history-driver "$AW_HISTORY_DRIVER" \
  --run "$AW_RUN" --pagination-instruction --out "$AW_RUN/audit.json"
```

## Action recovery, successor indices, and the default cache

Use the completed Guided ReAct and full receipt runs from the small Qwen
commands and the frozen runtime drivers. The recovery and control replay
the same original reply through the first unusable action. Both
regenerate the suffix on the same model service. The recovery arm
replaces the unusable reply in the prompt with a request for an
executable cell. The historical runs used 24 workers per arm and seed 42.

For the successor index comparison, replay each recovered trajectory
through its first pagination review. Both continuations enable recovery,
show the same request history, and generate fresh replies beyond that
point. Only the receipt shows the computed indices. The historical pair
used 12 workers per arm on a shared model service.

The fixed actor cache run takes the recovery replies as replay inputs.
It aborts if any model input needs a new reply. It runs native AppWorld
and checks the logical request log, tool observations, final databases,
and native grades. The following commands run the complete original
splits for either Qwen3.5-4B or Qwen3.5-9B using its pinned service.

```bash
(
  AW_RUNTIME="$AW_CODE/frozen/runtime"
  AW_RUNTIME_DRIVERS="$AW_RUNTIME_CODE/frozen/runtime"
  AW_RECOVERY="$AW_RUNTIME_DRIVERS/recovery/benchmark_appworld_agent.py"
  AW_LIVE_CONTROL="$AW_RUNTIME_DRIVERS/live-control/benchmark_appworld_agent.py"
  AW_MATCHED="$AW_RUNTIME_DRIVERS/matched-review/benchmark_appworld_agent.py"
  AW_CACHE="$AW_RUNTIME_DRIVERS/default-cache/benchmark_appworld_agent.py"
  AW_MODEL="${AW_SMALL_MODEL:?Set qwen3.5-4b or qwen3.5-9b}"
  AW_API="${AW_SMALL_API:?Set the model URL ending in /v1}"
  for aw_split in dev test_normal test_challenge; do
    aw_prefix="$AW_ROOT/runs/small-qwen/$AW_MODEL/$aw_split"
    aw_case="$AW_ROOT/runs/runtime/$AW_MODEL/$aw_split"
    aw_guided="$aw_prefix/guided"
    aw_receipt="$aw_prefix/commit-page-check-receipt"
    AW_DRIVER="$AW_RECOVERY" AW_JOBS=24 run_arm "$aw_case/recovery" \
      --split "$aw_split" --guided --mode commit-page-check-receipt --review-on-page-gap \
      --reference "$aw_guided" --model-replay "$aw_receipt" --repair-empty-action

    if [[ "$AW_MODEL" == qwen3.5-9b && "$aw_split" != dev ]]; then
      AW_DRIVER="$AW_LIVE_CONTROL" AW_JOBS=24 run_arm "$aw_case/live-control" \
        --split "$aw_split" --guided --mode commit-page-check-receipt --review-on-page-gap \
        --reference "$aw_guided" --model-replay "$aw_receipt" --resume-at-empty-action
      "$AW_PY" "$AW_RUNTIME/recovery/audit/appworld_action_recovery.py" \
        --control "$aw_receipt" --treatment "$aw_case/recovery" --driver "$AW_RECOVERY" \
        --live-control "$aw_case/live-control" --live-driver "$AW_LIVE_CONTROL" \
        --out "$aw_case/recovery-pair.json"
    fi

    review_arm() {
      AW_DRIVER="$AW_MATCHED" AW_JOBS=12 run_arm "$aw_case/matched/$1" \
        --split "$aw_split" --guided --mode "$1" --review-on-page-gap --repair-empty-action \
        --reference "$aw_guided" --model-replay "$aw_case/recovery" --resume-at-page-review
    }
    review_arm commit-page-check-history &
    aw_history_pid=$!
    review_arm commit-page-check-receipt &
    aw_receipt_pid=$!
    aw_status=0
    wait "$aw_history_pid" || aw_status=$?
    wait "$aw_receipt_pid" || aw_status=$?
    if (( aw_status != 0 )); then exit "$aw_status"; fi
    "$AW_PY" "$AW_RUNTIME/matched-review/audit/appworld_matched_page_review.py" \
      --run "$aw_case/matched" --driver "$AW_MATCHED" --source-driver "$AW_RECOVERY" \
      --out "$aw_case/matched/audit.json"

    AW_DRIVER="$AW_CACHE" AW_JOBS=12 AW_API=http://127.0.0.1:1/v1 \
      run_arm "$aw_case/cached" --split "$aw_split" --mode selective-page-receipts \
      --reference "$aw_guided" --model-replay "$aw_case/recovery" --replay-only
    "$AW_PY" "$AW_RUNTIME/default-cache/audit/appworld_api_doc_reuse_results.py" \
      --data "$AW_ROOT/data" --control "$aw_case/recovery" \
      --treatment "$aw_case/cached" --driver "$AW_CACHE" --out "$aw_case/cache-audit.json"
  done
)
```

The cache audit counts each replayed episode once and its two native
grades separately. Both cached and uncached arms charge every logical
attempt against the same episode limits. Logical attempts rejected by
the cell limit are distinct from native dispatches. The cache report
gives the breakdown by pages, details, documentation, invariant
supervisor reads, and confirmed duplicate write rejections. The live
control's native dispatch count is the number of entries in the native
`logs/api_calls.jsonl` files for its completed episodes. Live inference can
produce different actor trajectories under a different serving schedule.

### Independent rollouts at the same generation seed

For the Qwen3.5-4B replication, start each policy from the native initial
state on both complete test splits. Both arms use the same service, seed,
budget and review gate. They generate their own prefixes and use twelve
workers per arm. The fresh run audit counts agreement at the first review
and checks that every model reply was generated live.

```bash
(
  AW_DRIVER="$AW_RUNTIME_CODE/frozen/runtime/fresh-review/benchmark_appworld_agent.py"
  AW_MODEL=qwen3.5-4b
  AW_API="${AW_SMALL_API:?Set the Qwen3.5-4B URL ending in /v1}"
  AW_JOBS=12
  for aw_split in test_normal test_challenge; do
    aw_run="$AW_ROOT/runs/fresh-review/$aw_split"
    fresh_arm() {
      run_arm "$aw_run/$1" --split "$aw_split" --mode "$1" \
        --guided --review-on-page-gap --repair-empty-action
    }
    fresh_arm commit-page-check-history &
    aw_history_pid=$!
    fresh_arm commit-page-check-receipt &
    aw_receipt_pid=$!
    aw_status=0
    wait "$aw_history_pid" || aw_status=$?
    wait "$aw_receipt_pid" || aw_status=$?
    if (( aw_status != 0 )); then exit "$aw_status"; fi
    "$AW_PY" "$AW_CODE/frozen/runtime/fresh-review/audit/appworld_fresh_page_review.py" \
      --run "$aw_run" --driver "$AW_DRIVER" --out "$aw_run/paired-audit.json"
  done
)
```

## Reproduce the other comparisons

Use the same `run_arm` function and episode budgets. First run the Qwen
counts and receipt comparison with the always review control.

```bash
run_selective_split() {
  local split="$1" run="$2" mode
  run_arm "$run/guided" --split "$split" --guided --mode react
  for mode in status pagination; do
    run_arm "$run/selective-$mode" --split "$split" --guided --mode "commit-$mode" \
      --review-on-page-gap --reference "$run/guided"
  done
}
(
  AW_DRIVER="$AW_CODE/frozen/selective-review.py"
  for aw_split in test_normal test_challenge; do
    aw_run="$AW_RUNS/qwen-selective/$aw_split"
    run_selective_split "$aw_split" "$aw_run"
    run_arm "$aw_run/pagination" --split "$aw_split" --guided --mode commit-pagination \
      --reference "$aw_run/guided"
    "$AW_PY" paper/analysis/appworld_commit_results.py --phase test \
      --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" --out "$aw_run/audit.json"
    "$AW_PY" paper/analysis/appworld_agent_replay.py \
      --driver "$AW_CODE/frozen/observed-page-replay.py" \
      --observed-pages "$aw_run/selective-pagination" --out "$aw_run/observed-page-replay"
  done
)
```

The Dev receipt ablations include three additional controls and one
additional selective arm. Use the same frozen runner.

```bash
(
  AW_DRIVER="$AW_CODE/frozen/selective-review.py"
  aw_run="$AW_RUNS/qwen-selective/dev"
  run_selective_split dev "$aw_run"
  for aw_mode in review status evidence pagination write-read; do
    run_arm "$aw_run/$aw_mode" --split dev --guided --mode "commit-$aw_mode" \
      --reference "$aw_run/guided"
  done
  run_arm "$aw_run/selective-evidence" --split dev --guided --mode commit-evidence \
    --review-on-page-gap --reference "$aw_run/guided"
  "$AW_PY" paper/analysis/appworld_commit_results.py --phase selective \
    --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" --out "$aw_run/audit.json"
)
```

Serve the Gemma endpoint before running the same selective arms with
the second backbone. The commands use one GPU and generate fresh Guided
ReAct trajectories. For the historical Challenge run, we used the
[continuation runner](../../scripts/continue_appworld_replica_run.py) to
keep the existing Guided ReAct grades and finish the split on two
identically configured servers. It checks completed steps from an
interrupted episode before making a fresh model call. At the end it
verifies that the archived files and task-to-replica assignments were
preserved across the three arms.

If a repaired episode finishes after the coordinator recorded an error,
wait for the coordinator to exit and rebuild the comparison offline.
The command verifies each saved grade and continuation record before it
writes the three result files. Run the native split audit afterwards.

```bash
aw_replicas="$AW_RUNS/gemma-replicas/test_challenge"
"$AW_PY" scripts/continue_appworld_replica_run.py --assemble-only --out "$aw_replicas"
"$AW_PY" paper/analysis/appworld_cross_model_results.py \
  --data "$AW_ROOT/data" --driver "$AW_CODE/frozen/selective-review.py" \
  --run "$aw_replicas" --out "$aw_replicas/audit.json"
```

When the server rejects an actor request that exceeds its context window,
the current runner drops the oldest action and observation pairs. It
keeps the task and latest observation. Later requests start from the
remaining history, and each affected turn records the number of dropped
pairs in `discarded_history_pairs` for strict replay and recovery.

```bash
(
  AW_DRIVER="$AW_CODE/frozen/selective-review.py"
  AW_MODEL=gemma-4-31b-it
  AW_API=http://127.0.0.1:18794/v1
  AW_JOBS=16
  for aw_split in dev test_normal test_challenge; do
    aw_run="$AW_RUNS/gemma-selective/$aw_split"
    run_selective_split "$aw_split" "$aw_run"
    "$AW_PY" paper/analysis/appworld_cross_model_results.py \
      --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" --out "$aw_run/audit.json"
  done
)
```

Repeat the primary instruction comparison with Gemma. Both variants
reuse the corresponding audited Guided ReAct run from the previous
commands. The frozen Gemma driver retains input history after context
trimming. The historical Dev run used one replica. The test runs used
two replicas with the same weights, engine and serving options, and
assigned both continuations of each task to the same replica. To run
with two replicas, launch the second Gemma service on another GPU at
port 18804 and set `AW_GEMMA_SECOND_API=http://127.0.0.1:18804/v1`.

```bash
(
  AW_DRIVER="$AW_CODE/frozen/gemma-pagination-instruction.py"
  AW_MODEL=gemma-4-31b-it
  AW_API=http://127.0.0.1:18794/v1
  AW_JOBS=16
  for aw_split in dev test_normal test_challenge; do
    aw_run="$AW_RUNS/gemma-instruction/$aw_split"
    aw_guided="$AW_RUNS/gemma-selective/$aw_split/guided"
    if [[ "$aw_split" != dev && -n "${AW_GEMMA_SECOND_API:-}" ]]; then
      "$AW_PY" scripts/continue_appworld_replica_run.py --pagination-instruction \
        --driver "$AW_DRIVER" --source "$aw_guided" --out "$aw_run" --jobs "$AW_JOBS" \
        --endpoint "$AW_API" --endpoint "$AW_GEMMA_SECOND_API"
    else
      mkdir -p "$aw_run"
      ln -s "$aw_guided" "$aw_run/guided"
      for aw_mode in commit-page-check commit-page-check-receipt; do
        run_arm "$aw_run/$aw_mode" --split "$aw_split" --guided --mode "$aw_mode" \
          --review-on-page-gap --reference "$aw_run/guided"
      done
    fi
    "$AW_PY" paper/analysis/appworld_cross_model_results.py \
      --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" \
      --pagination-instruction --out "$aw_run/audit.json"
  done
)
```

Run independent verification on Qwen Dev.

```bash
(
  AW_DRIVER="$AW_CODE/frozen/independent-review.py"
  aw_run="$AW_RUNS/independent-review/dev"
  run_arm "$aw_run/guided" --split dev --guided --mode react
  for aw_mode in verify-counts verify-pages; do
    AW_JOBS=16 run_arm "$aw_run/$aw_mode" --split dev --guided --mode "$aw_mode" \
      --reference "$aw_run/guided"
  done
  "$AW_PY" paper/analysis/appworld_verifier_results.py \
    --data "$AW_ROOT/data" --driver "$AW_DRIVER" --run "$aw_run" --out "$aw_run/audit.json"
)
```

The implementation can reuse a completed write review before an
action-only submission when it sees the same page gaps. Replay all
three splits with recorded actor replies to measure model calls saved.
The comparison aborts if a changed model input needs a new reply.

```bash
(
  AW_DRIVER="$AW_RUNTIME_CODE/scripts/benchmark_appworld_agent.py"
  for aw_split in dev test_normal test_challenge; do
    aw_run="$AW_RUNS/page-review-reuse/$aw_split"
    aw_guided="$AW_RUNS/pagination-instruction/$aw_split/guided"
    run_arm "$aw_run/control" --split "$aw_split" --mode selective-pages --no-reuse-observed-details \
      --reference "$aw_guided"
    run_arm "$aw_run/reuse" --split "$aw_split" --mode selective-pages --no-reuse-observed-details \
      --reuse-page-review --replay-only \
      --reference "$aw_guided" --model-replay "$aw_run/control"
    "$AW_PY" paper/analysis/appworld_review_reuse_results.py \
      --data "$AW_ROOT/data" --driver "$AW_DRIVER" --control "$aw_run/control" \
      --treatment "$aw_run/reuse" --out "$aw_run/audit.json"
  done
)
```

Use the fresh page-only control above to measure the effect of reusing
detail responses. The audit replays the recorded model replies against
fresh AppWorld instances and checks the trajectory, logical tool calls,
and native grade for every task.

```bash
for aw_split in dev test_normal test_challenge; do
  aw_run="$AW_RUNS/page-review-reuse/$aw_split"
  "$AW_PY" paper/analysis/appworld_agent_replay.py \
    --driver "$AW_RUNTIME_CODE/scripts/benchmark_appworld_agent.py" --observed-details "$aw_run/control" \
    --out "$aw_run/detail-reuse"
done
```

To measure the additional dispatches saved by reusing empty pages, run
the same replay with the audited offset API rules enabled. Compare the
same split's native dispatch totals from the two `equivalence.json`
files. The audit checks both against the same original observations,
native scores and request logs.

```bash
for aw_split in dev test_normal test_challenge; do
  aw_run="$AW_RUNS/page-review-reuse/$aw_split"
  "$AW_PY" paper/analysis/appworld_agent_replay.py \
    --driver "$AW_CODE/frozen/empty-page-tails.py" --observed-details "$aw_run/control" \
    --empty-page-tails --out "$aw_run/empty-page-tails"
done
```

### Replay the explicit receipt policy with cached reads

Use the completed Qwen and Gemma pagination receipt runs above.
The replay reexecutes every recorded cell from its original task
state. It uses each saved model reply only at the matching input and
compares the observations, logical request log and native grade.
The aggregate audit also checks final database bytes and reconciles
historical assertion counts by grading the paired states in one
environment.

```bash
aw_cache="$AW_RUNS/receipt-cache"
mkdir -p "$aw_cache"
cp "$AW_RUNTIME_CODE/scripts/benchmark_appworld_agent.py" "$aw_cache/driver.py"
cp "$AW_RUNTIME_CODE/scripts/appworld_chat.py" "$aw_cache/"
cp "$AW_CODE/paper/analysis/appworld_agent_replay.py" "$aw_cache/"
for aw_model in qwen gemma; do
  aw_suite=pagination-instruction
  if [[ "$aw_model" == gemma ]]; then aw_suite=gemma-instruction; fi
  for aw_split in dev test_normal test_challenge; do
    aw_replay="$aw_cache/$aw_model-$aw_split"
    "$AW_PY" "$aw_cache/appworld_agent_replay.py" --driver "$aw_cache/driver.py" \
      --cached-receipts "$AW_RUNS/$aw_suite/$aw_split/commit-page-check-receipt" \
      --out "$aw_replay" || test -f "$aw_replay/equivalence.json"
  done
done
"$AW_PY" "$AW_CODE/paper/analysis/appworld_write_reuse_results.py" --read-cache \
  --run "$aw_cache" --data "$AW_ROOT/data" --out "$aw_cache/aggregate.json"
```

The `--dev-api-costs` switch to `appworld_cross_model_results.py`
adds the native request decomposition for either model's complete
Dev pagination instruction comparison. Pass `--pagination-instruction`
and the corresponding frozen driver as above. The audit counts
attempts before and after the shared hold and matches repeated
rejections to earlier successes in the native request log.

Run the earlier automatic reads comparison using the upstream ReAct
prompt and the frozen automatic reads runner. Selected held-out
trajectories were inspected after that comparison's policies were
frozen. The paper reports it separately from the Dev-specified
selective review experiments.

```bash
(
  AW_DRIVER="$AW_CODE/frozen/automatic-reads.py"
  for aw_split in dev test_normal test_challenge; do
    aw_run="$AW_RUNS/automatic-reads/$aw_split"
    run_arm "$aw_run/react" --split "$aw_split" --mode react
    for aw_mode in generic receipt probe reuse; do
      run_arm "$aw_run/$aw_mode" --split "$aw_split" --mode "$aw_mode" \
        --reference "$aw_run/react"
    done
    "$AW_PY" paper/analysis/appworld_agent_audit.py \
      --data "$AW_ROOT/data" --run "$aw_run" --out "$aw_run/audit.json"
    "$AW_PY" paper/analysis/appworld_agent_replay.py \
      --probe "$aw_run/probe" --driver "$AW_DRIVER" --out "$aw_run/reuse-replay"
    "$AW_PY" paper/analysis/appworld_agent_replay.py --reuse "$aw_run/reuse" \
      --driver "$AW_CODE/frozen/automatic-reads-budget-fix.py" --out "$aw_run/budget-replay"
  done
)
```

The analysis commands live in `paper/analysis/`. The protocols describe
the matched comparisons. [Pagination instruction](../../research/appworld-pagination-prompt.md) ·
[Selective review](../../research/appworld-selective-eval.md) ·
[Gemma replication](../../research/appworld-cross-model.md) ·
[Independent verification](../../research/appworld-independent-review.md) ·
[Automatic reads and reuse](../../research/PROTOCOL.md)

## Audit archived results

Auditing historical grades from source requires the internal `run.json`,
`results.json`, and the `task.json`, `score.json`, `summary.json`, and
`trajectory.jsonl` files for each task. Fixed actor replay also reads
the saved native request logs. Fresh runs produce these files locally.
AppWorld releases its public code under Apache 2.0 and requires encrypted
distribution of protected assets and their derivatives. The benchmark
data, private engine, and raw episode outputs remain in the archive.
The supplement provides Apache 2.0 runner templates and anonymous
aggregates for research on the simulated apps.
[AppWorld terms](https://github.com/StonyBrookNLP/appworld/blob/42b5bcf3cd334fee33f0c37c02070a9f5807add5/README.md#lock_with_ink_pen-license)

To audit a relocated internal archive, copy referenced arms in place of
their symlinks and keep the original layout and manifest bytes. For
independent review, pass `--prompt "$AW_PROMPT"` if the prompt path has
moved. Its SHA-256 must match the manifest. Fixed actor replay and timeout
recovery execute AppWorld. They need the original reference paths,
prompt, data root, and Docker image to resolve as recorded. The 642-task
detail replay uses `frozen/detail-response-reuse.py` and passes the
archived page-only run with empty-action recovery to `--observed-details`.
The replay analyzer keeps the same checks with `--empty-page-tails`
omitted and adds the empty-page counters when enabled.

The archive checksum manifest covers every packaged runner. The fresh
review reuse command uses the current runner for its replay-only flag.
Use the matching frozen file below when auditing historical runs.

| Package runner under `frozen/` | SHA-256 |
| --- | --- |
| `qwen-pagination-instruction.py` | `d5ca2613540735f1dcb3287a91589971e7a7e4a5a0d8ca667e7d4cd81405050d` |
| `qwen-page-history-dev.py` | `8dc7084fc011f30e69796a816fe05558939cbc488ccbebbc6930b3a63f17bac6` |
| `gemma-pagination-instruction.py` | `e52c3c876cbff640f7cd7f19a996c9fa2f38677577076e9e4726db569d5e6c7a` |
| `selective-review.py` | `831849ee3fb833f7880e49d6ee2af61927a8717dd96b0c77b4e62fbf684ec139` |
| `independent-review.py` | `bac0ced8d20f3a2e9d2be343209ed6a643f1d8395c167b075b3d3379acf93047` |
| `observed-page-replay.py` | `505cd6525f2dc46541d3c859e676d98b35f97cfed0e42965e73cd752c6313d84` |
| `page-review-reuse.py` | `24e9edc9b83c07ed33fde2ad8841c8e0b2f28f51afa3ee2fdc3392f7d10d2565` |
| `detail-response-reuse.py` | `88cfcb4e182bc7ee4559231c3c3601ab865227a05ebe35d9601934bc8b09c870` |
| `empty-page-tails.py` | `80ce41defb549490c17f890df9aa87f1604ecd554e8d61b509a272dfbf24bc78` |
| `automatic-reads.py` | `e657002f43583084cc771a95e24df753afd95354cd89f0a894b6dd464a2b7cec` |
| `automatic-reads-budget-fix.py` | `f9150a31d32030188aa10e1ade4114338539851441970d79030a5280dde488e4` |
