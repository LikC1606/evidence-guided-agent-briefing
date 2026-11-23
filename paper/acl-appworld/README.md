# AppWorld agent paper

The main experiment compares an explicit pagination instruction,
the same instruction with query history, and a full receipt that also
lists unchecked successor pages. The three arms share the same first
pending proposal. All runs use the original AppWorld tasks, initial
states, API environment, and evaluator. The reproduction guide covers
fresh runs and offline checks of the published effects.

The main text also gives the direct comparison between scope history and
explicit successor indices after enabling unusable-action recovery in
both arms. It finds a Normal gain on Qwen3.5-9B and uncertain Challenge
gains on both small Qwen3.5 checkpoints. Four additional full-split
checkpoint comparisons document where the effect does not carry over.
[Matched continuations](../../research/appworld-matched-page-review.md) ·
[Additional models](../results/appworld-additional-small-models-20261121.md)

With Qwen3.5-4B, we also generate both arms from the native initial
state on both test splits. Receipts improve task completion from
55 to 69 out of 168 on Normal and from 69 to 76 out of 417 on Challenge.
The Challenge interval spans zero. The matched continuations isolate
the receipt at a common proposal. The independent runs include
variation in the agent's exploration before the proposal.
[Independent rollout audits](../../research/appworld-fresh-rollouts.md)

The [action recovery and cache appendix](action-recovery-cache.tex)
reports a matched live comparison of Qwen3.5-9B action recovery and
the cache replay of the recovery trajectories for Qwen3.5-4B and 9B
on both full test splits.
[Run records and launchers](../../research/appworld-selective-pages.md#pagination-receipts-with-action-recovery-and-read-reuse).

The [plan preparation appendix](plan-failure-recovery.tex) compares
executable plans with redrafting and independent review. It also compares
two live continuations after the same preparation failure and reports a
fixed-trajectory control that reserves the planning turns.
[Run records and reproduction](../../research/appworld-optimization-handoff.md#2026-11-22-规划失败后的对话恢复).

[Manuscript](main.tex) · [Reproduction guide](REPRODUCE.md) ·
[Primary results](../results/appworld-agent-pagination-instruction-20261120.md) ·
[Small Qwen results](../results/appworld-small-qwen-20261120.md) ·
[Additional small-model results](../results/appworld-additional-small-models-20261121.md) ·
[Primary protocol](../../research/appworld-pagination-prompt.md) ·
[Archive protocol for automatic reads](../../research/PROTOCOL.md) ·
[Agent runner](../../scripts/benchmark_appworld_agent.py) ·
[Automatic reads on Dev](../results/appworld-agent-dev-20261119.md) ·
[Automatic reads on Test Normal](../results/appworld-agent-test-normal-20261119.md) ·
[Automatic reads on Test Challenge](../results/appworld-agent-test-challenge-20261119.md) ·
[Result aggregation](../analysis/appworld_agent_results.py) ·
[Offline paired analysis](../analysis/appworld_aggregate_pairs.py) ·
[Grade and trajectory audit](../analysis/appworld_agent_audit.py) ·
[Replay analysis](../analysis/appworld_agent_replay.py)

The [Dev follow-up](../results/appworld-agent-commit-dev-20261119.md)
strengthens the shared ReAct prompt and compares three review policies
before writes and completion. Run it with `--split dev --guided`. Use
`--mode react` for the `guided` output and pass that directory as
`--reference` for `--mode commit-review`, `--mode commit-status`, and
`--mode commit-evidence`. Name their output directories `review`,
`status`, and `evidence` under the same comparison root. The
[Dev audit](../analysis/appworld_commit_results.py) takes `--data` for
the AppWorld data directory, `--run` for the comparison root, and `--out`
for the JSON report.

The [receipt ablation](../results/appworld-agent-selective-dev-20261119.md)
adds `pagination` (`--mode commit-pagination`) and `write-read`
(`--mode commit-write-read`). Both use the same `guided` reference. Use
`--phase ablation` in the audit to include these arms.
For selective review, run the `commit-status`, `commit-evidence`, and
`commit-pagination` modes with `--review-on-page-gap`. Name the outputs
`selective-status`, `selective-evidence`, and `selective-pagination`.
The flag holds a proposed write or submission only
when an observed full page has no observed successor in the same scope.
Use `--phase selective` to audit all nine arms. Archived control directories
can be linked into the comparison root.

The [selective test protocol](../../research/appworld-selective-eval.md)
uses the guided prompt and four arms on each complete test split. Run
`guided`, `selective-status`, `selective-pagination`, and `pagination`
as above with `--split test_normal` or `--split test_challenge`. The audit
uses `--phase test`, `--run` for the split directory, and `--driver` for the
frozen runner. Its report contains aggregate paired results. Cross-app
scores use the native metadata's required application count.
[Selective test results](../results/appworld-agent-selective-test-20261119.md)

Add `--reuse-observed-pages` to selective pagination to serve repeated
successful page reads from the current episode. The budget counts every
attempt. The native client counts actual dispatches. To repeat the
fixed actor experiment, pass an archived `selective-pagination` run to
`appworld_agent_replay.py --observed-pages` with the current `--driver`
and a new `--out` directory. The audit reexecutes every official task
and checks the actor transcript, native request log, grade, and costs.
[Page reuse protocol](../../research/appworld-observed-page-replay.md) ·
[Page reuse results](../results/appworld-agent-observed-pages-20261119.md)

For actor-controlled continuation, add `--page-cursors` to the selective
pagination policy. The review offers a cursor ID for each eligible query.
The actor can call `egab_read_pages` with that ID in its next cell. Use
`--phase cursor` in the commit audit with the outputs named `guided`,
`selective-pagination`, and `page-cursors`.
[Cursor design and evaluation](../../research/appworld-page-cursors.md)

Add `--merge-page-sizes` to selective pagination to recognize missing
successors already covered by a wider page in the same query and state.
Use `--phase coverage` with the treatment output named
`merged-pagination` and the same two reference directories.
For the complete test replay, point `--model-replay` at the archived
`selective-pagination` run for that split.
[Page coverage and cursor results](../results/appworld-agent-page-coverage-20261119.md)

Use the AppWorld 0.1.0 data in the run root and AppWorld 0.1.3.post1 in
both the scoring Python environment and the actor's Docker image. The
held-out prompt is `experiments/prompts/react_code_agent/instructions.txt`
at AppWorld commit `42b5bcf3cd334fee33f0c37c02070a9f5807add5`. Supply it
with `--prompt`, specify the image with `--image`, and point `--api-base`
to the local Qwen3.5-27B BF16 chat service. Run `--mode react` for each of
`--split test_normal` and `--split test_challenge`. Then pass that split's
ReAct output as `--reference` for the other four modes: `generic`,
`receipt`, `probe`, and `reuse`. Use paths to distinct output directories
for each policy.

The reported held-out runs use vLLM 0.25.0 with a 32,768-token context,
eager execution, prefix caching, and the Mamba cache in align mode.
Model prompt and completion token totals include the replayed prefix.
Elapsed time in the audit includes service queueing, world replay, and
grading under concurrent execution. It records run cost and does not
measure the latency of five independently served agents.

Run the aggregation with `--check-matched` and the official split file.
The audit reads saved scores and traces from all five run directories.
Pass a completed automatic read run to `appworld_agent_replay.py` with
`--probe` to compare its exact actor code with and without reuse. Pass
the original reuse run with `--reuse` to verify the accounting fix at
the same actor code. Keep the original ReAct reference available. The
script writes every triggered case to `equivalence.json` and exits with
status 1 if any grade, observation, receipt, or call count differs.

The repository runner counts reuse against AppWorld's per-cell limit.
The [accounting audit](../results/appworld-agent-budget-audit-20261119.json)
records the frozen and corrected driver hashes. The live Challenge reuse
API counts in the manuscript reflect the corrected replay.

Build with the official ACL style files. Place `acl.sty` and
`acl_natbib.bst` on the TeX search path. Run `pdflatex main`,
`bibtex main`, and two further passes of `pdflatex main`.
