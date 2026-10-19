# ReasoningBank component reuse

Upstream: <https://github.com/google-research/reasoning-bank>

Commit: `ed80611788292ea739f1effd31f16c53823b8a0d`.

Copyright 2026 Google LLC. Apache License 2.0; see [LICENSE](LICENSE).
No upstream NOTICE file is present at this commit.

`scripts/_vendor_reasoningbank.py` contains the unchanged `SUCCESSFUL_SI` and
`FAILED_SI` definitions from `WebArena/prompts/memory_instruction.py`, and the
unchanged `format_trajectory` function from `WebArena/induce_memory.py`.
The adaptation extracts just these definitions and omits the other code and
dependencies. `scripts/reasoningbank_prior.py` is EGAB's new offline FIRE adapter;
it adds factual-verification context after the original prompt and retains
saved model inputs as observations alongside the original trajectory format.

This is component reuse, **not a reproduction of the ReasoningBank paper**.
The FIRE adapter does not include retrieval, embeddings, self-judging, online
memory updates, or MaTTS. The frozen FIRE implementations are not changed.

The separate [AppWorld source-context component](../../scripts/appworld_source_memory.py)
also reuses the unchanged two prompt constants. It prepares public-source
model-judge input, strictly collects an externally saved label, and selects the
successful/failed extraction branch without opening a private grader. Its judge
prompt is an EGAB domain adaptation informed by the author's actual SWE flow,
not a copied WebArena judge. It has no live transport, semantic retrieval,
persistent presentation, or online accumulation. See the
[parity record](../../paper/reasoningbank-parity.md) for exact differences and
remaining requirements; neither AppWorld component is a full baseline.

## Offline use

From the project root:

```bash
python -m scripts.reasoningbank_prior prepare \
  --run-dir <development-run-with-arm-fire> \
  --development-manifest <development-manifest.json> \
  --evaluation-manifest <frozen-evaluation-manifest.json> \
  --output <prepared.json>

# Separately pass prepared.json's messages to the configured DeepSeek/GLM
# client on node 022, and save the returned text as extraction.md.

python -m scripts.reasoningbank_prior collect \
  --prepared <prepared.json> --response <extraction.md> \
  --output <experience-candidates.json>
```

Both commands are offline and make no API calls. Manifests use the existing
FIRE `tasks` list (`id`, `claim`, and development `label`). Source episodes must
have `arm: fire`, a completed boolean correctness result, and saved
`calls/*/{request,response}.json`. Correctness is checked against development
labels; labels are not added to the extraction prompt. A completed incorrect
answer is a failure experience; absent/invalid outcomes and incomplete traces
are skipped. All development/evaluation IDs and normalized claim texts must be
disjoint. The output retains source hashes, feedback provenance and unmodified
extracted prose. `collect` rejects changed source files.

These checks cannot establish that a declared evaluation set is historically
unseen, detect every paraphrased duplicate, or remove hidden information already
embedded in the saved prompts. Use baseline-only traces from a declared
development split, frozen before the new evaluation, with no sibling-arm
material. Prior FIRE results have already informed this project: relabeling
those tasks as a fresh holdout is invalid.

Candidates remain `needs_review`. Endpoint correctness does not validate the
model's explanation. Review source observations and supply applicability,
falsification, rival, and a legal test under the existing EGAB card contract
before rendering a prior. Preserve the same reviewed experience content for
the prose control. No automatic promotion to a validated EGAB card is provided,
and no efficacy improvement has been measured by this implementation.

The subsequent adapted-memory development screen is documented in
[the results report](../../history/docs/fire-reasoningbank-screen-results-20261015.md):
32 paired full FIRE episodes, 25/32 correct for FIRE and 24/32 for memory,
with 2.01 times the online tokens. This candidate did not pass its frozen screen.
