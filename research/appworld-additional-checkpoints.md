# AppWorld pagination receipts on additional small models

This follow-up to the [small Qwen comparison](appworld-small-qwen.md)
adds two earlier Qwen instruction checkpoints and small instruction
checkpoints from Google and Mistral. Qwen3-4B-Instruct-2507 provides an
earlier 4B counterpart to Qwen3.5-4B. Gemma 4 E4B extends the Gemma
comparison to a smaller model. Ministral 3 8B adds a third family.

| Served model | Weights | Revision |
| --- | --- | --- |
| qwen2.5-7b-instruct | [Qwen2.5-7B-Instruct](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) | a09a35458c702b33eeacc393d103063234e8bc28 |
| qwen3-4b-instruct-2507 | [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) | cdbee75f17c01a7cc42f958dc650907174af0554 |
| gemma-4-e4b-it | [Gemma 4 E4B IT](https://huggingface.co/google/gemma-4-E4B-it) | 4ecc2ba63bcac23ba4a767fc87025b1450f84c9c |
| ministral-3-8b-instruct-2512 | [Ministral 3 8B Instruct BF16](https://huggingface.co/mistralai/Ministral-3-8B-Instruct-2512-BF16) | f6fae9795746f63c9be8344932f01275f3c63734 |

For each checkpoint, score all 57 Dev, 168 Test Normal and 417 Test
Challenge tasks with AppWorld data 0.1.0 and native engine 0.1.3.post1.
The four arms are Guided ReAct, explicit pagination instruction, scope
history and full receipt. The review arms share the first eligible
action, archived prefix and pagination instruction. The full receipt
adds unchecked successor indices to the scope history. The planned
matrix contains 10,272 native grades.

Use the previous frozen instruction and history runners and their
shared actor prompt. Serve BF16 weights with vLLM 0.25.0 on H200 with
a 32,768-token limit, prefix caching, eager execution and up to 48
sequences per service. Use 24 runner workers per arm, temperature 0,
seed 42, 30 actor turns, 1,536 generated tokens per turn, and 800
episode API attempts with 200 calls per cell. The chat request disables
thinking on models whose template supports the option. Preserve arm
settings during transport recovery and verify each replayed prefix.

The two Qwen services share the first H200 and each uses a vLLM memory
fraction of 0.42. Gemma started at 0.38 on the second H200. Ministral
started at 0.22 on that GPU, with the Hugging Face model format, the
native Mistral tokenizer and text inference. The serving flags are
`--config-format hf --tokenizer-mode mistral --load-format safetensors
--language-model-only`. The Ministral copies of the frozen drivers
omit the `chat_template_kwargs` field so the server can apply its native
template. The prompt messages and decoding limits are shared.

After Gemma finished its Normal Guided ReAct arm, the service resumed
with a memory fraction of 0.26. After Ministral finished its first Dev
Guided ReAct attempt, the service resumed at 0.29. The latter startup
needed a retry when a concurrent workload released GPU memory during
profiling. Both moves took place between arms and kept the checkpoint,
context length, decoding settings, and episode budgets. Original and
replacement service manifests and the retry log are in the campaign
directory. Ministral started all four Dev arms with 24 workers. One Dev
Guided ReAct transport failure resumed at 0.29 with the four-worker
recovery runner after replaying its saved prefix. Cache pressure led to
eight workers per arm on Normal at 0.29. Once Qwen3-4B finished all three
audits, Ministral started the Challenge Guided ReAct arm on the first
GPU at 0.46 with 16 workers. After the Normal audit, the second GPU
started an identical 0.46 replica for the Challenge continuations.

The [replica runner](../scripts/continue_appworld_replica_run.py) accepts
the archived Guided ReAct run and both frozen driver paths with
`--pagination-instruction` and `--page-history-driver`. It records the
source grades and trajectories in `source-archive.json`. The route file
`inference-routing.json` assigns alternating tasks in official split order
to the two fixed endpoints and keeps all three review arms on the assigned
endpoint. Each replica takes up to 16 tasks at once and runs instruction,
receipt, then history within each task. The Guided ReAct baseline stays
on its archived service. The campaign retains the frozen driver copies
and both Challenge service manifests. First-pass requests use a 240-second
timeout. The replica continuations use 1,200 seconds and can retry a
timeout after checking the saved prefix.

For a fresh two-replica Challenge run, generate the full Ministral
Guided ReAct arm with the frozen instruction driver, as in the small
Qwen reproduction guide. Set `AW_GUIDED` to that completed arm,
`AW_DRIVER` and `AW_HISTORY_DRIVER` to the two Ministral driver copies,
and `AW_RUN` to a fresh comparison directory. Both endpoints must serve
the pinned Ministral checkpoint with the above settings.

```bash
"$AW_PY" scripts/continue_appworld_replica_run.py \
  --source "$AW_GUIDED" --driver "$AW_DRIVER" --page-history-driver "$AW_HISTORY_DRIVER" \
  --out "$AW_RUN" --pagination-instruction --jobs 16 --timeout 1200 \
  --endpoint "$AW_PRIMARY_API" --endpoint "$AW_REPLICA_API"
"$AW_PY" paper/analysis/appworld_cross_model_results.py \
  --data "$AW_ROOT/data" --driver "$AW_DRIVER" --page-history-driver "$AW_HISTORY_DRIVER" \
  --run "$AW_RUN" --pagination-instruction --out "$AW_RUN/audit.json"
```

Report native task and scenario completion, cross-app completion, first
review coverage and model and API costs. Estimate paired changes with
95% scenario bootstrap intervals on each complete split. The two
primary contrasts compare the full receipt against instruction and
against scope history. Use the test splits for aggregate evaluation.
Model comparisons reflect their full training and serving setups under
one run seed.

All 12 model and split pairs passed the native grade and trace audit.
The offline export recomputes the 16 held-out comparisons from the
scenario counts. The Challenge replica audit preserved 417 Guided ReAct
grades, routed 209 and 208 tasks to the two replicas, and recorded zero
context retries. [Complete results](../paper/results/appworld-additional-small-models-20261121.md)
