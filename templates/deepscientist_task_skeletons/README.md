# DeepScientist Task Artifact Skeletons

These templates are no-GPU preparation artifacts. They are meant to be copied into an ignored local run root such as:

```text
<local-workspace>/egab_runs/no_gpu_artifact_prep/<task_slug>/
```

They are not experimental results. They do not establish direct DeepScientist availability. Before GPU execution, replace placeholder fields, regenerate task-specific evidence, and run:

```bash
python egab.py artifact-contract <task_root>
python egab.py verify <task_root>
```

Paper-facing task-family names must remain:

- Agent Failure Attribution
- LLM Inference Acceleration
- AI Text Detection

`T1`, `T3`, `B4`, `B6`, and `B8` may appear only as proxy, asset, or catalog labels.

Current local asset status and smoke-fill rules are maintained in `docs/deepscientist-asset-status-and-smoke-plan.md`.
