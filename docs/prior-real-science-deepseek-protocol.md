# Real scientific task screen: DeepSeek Flash

2026-10-06, v0.1. Freeze before scientific requests. This is a separate
development cohort using the gateway's deepseek-flash alias in normal mode.

The default GLM screen stopped at two length failures. Subsequent task-neutral
checks did not pass their strict zero-auxiliary-reasoning delivery gates.
Preserve all those outcomes. The GLM parameter bundle emitted non-code text;
DeepSeek Flash emitted an executable square function but reported 58 reasoning
tokens. This last check supports attempting normal-mode code delivery, not
claiming a passed non-thinking gate or scientific-task reliability. Requiring
zero reasoning is unnecessary for a fixed-budget prior comparison.

No more canaries, parameter searches or model searches in this round. Reuse
the exact data, split, task, B/M text, successful reference preflight and
execution/scoring rules from docs/prior-real-science-screen-protocol.md.
The model is deepseek-flash for every initial/revision call, temperature 0.6,
max_tokens 8192, timeout 240 seconds, one attempt and two workers. No extra
thinking flags. Record returned aliases and all available usage.

Freeze two fresh initial requests, then freeze the six N/B/M revisions together
after common public feedback. The maximum is eight scientific calls. Retain
the original delivery gate if neither initial predictor executes. No retries,
budget expansion, hidden-score incumbent or task replacement. Finish this
fixed screen and report its result, including a null or unusable-delivery result.

Data and local references are reused without refitting; bind matching hashes.
Final-test metrics are computed only after programs and predictions are saved.
Analyse actual revisions, separating prediction-quality from delivery
differences. Do not compare old models/modes causally or reinterpret their
failures. One property task, 512 fixed test cases and two unseeded draws are
development evidence, not independent-task replication or EGAB efficacy.

Artifacts: paper/analysis/results/prior_real_science_deepseek_raw/.
Runner: paper/analysis/run_prior_real_science_deepseek.py.
