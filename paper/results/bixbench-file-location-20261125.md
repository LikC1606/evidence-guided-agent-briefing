# Using an already listed path after a failed preview

We screened all 101 archived BixBench episodes in the existing
Python-native objective subset. In two episodes from the latest Qwen2.5-7B
adviser run, the file listing returned a nested path and the actor later
tried the basename alone. The preview failed. The historical 7B original
agent and first EGAB agent had 2 and 3 eligible episodes, respectively.
The 27B adviser archive had zero.

The BixBench adviser can optionally cite the earlier listing and exact
path when a failed preview has one matching basename in observed evidence.
It gives the note once per episode. The actor chooses whether to read the
file. The option is `--cite-file-location`.

Both comparisons replayed the original model decisions before the
qualifying failure, reexecuted the tools on separate native scratch
workspaces, and checked the full shared prompt against the archive. The
experimental prompt added one short note to the failed preview receipt.
Qwen2.5-7B-Instruct sampled both continuations on physical GPU 0 with
the original 12-turn budget, 2,048 generated tokens per turn, temperature
zero and seed 42.

| Outcome on the two matched episodes | Control | Cited path |
| --- | ---: | ---: |
| Target file opened by the next turn's preview | 0/2 | 1/2 |
| Target file opened by any later preview | 0/2 | 2/2 |
| Target file opened by preview or Python | 1/2 | 2/2 |
| Correct final answer | 0/2 | 0/2 |

In one pair the control's Python output showed rows from the same
workbook. The advised continuation previewed the workbook but stopped
before running Python. In the other pair the advised continuation
opened the workbook and then hit column errors during analysis.
The experiment supports a local recovery result. The final answer
score stayed at zero.

The experiment reused the archived population and did not rerun the
entire benchmark. The matched sample contains only two episodes.
The implementation is in
[`benchmark_bixbench_egab.py`](../../scripts/benchmark_bixbench_egab.py).
The matching rule now uses the same
[source binding](../../scripts/source_binding_feedback.py)
as the typed identifier comparison in AutomationBench.
All ten BixBench tests passed.

The local archive is
`/data/lzh/workspace/outputs/research/egab-bixbench-file-location-20261125.Glr4eW`.
It contains `evaluate.py`, `coverage.json`, `results.json`, and all four
continuations with their initial live prompts.
