# Development Pilot Execution

Status: executable preparation, unfunded. No prospective source or target model
calls have been made. The proposed batch is three source families and the first
four development families in the recorded order, with two repeats of each of
four arms: 3 acquisition episodes, 3 extraction requests, and 32 target episodes.
This is a feasibility batch with four target-family clusters, not a powered
confirmation experiment. All tasks are train development tasks.

The [published-baseline parity review](reasoningbank-parity.md) now treats this
structural draft as a possible information ablation. Separate offline
source-context preparation retains query/feedback and restores judge-based
success/failure extraction. It is not connected to this frozen launcher; a new
plan and budget are required before a faithful memory baseline can be run.

## Fixed Adaptation

Implementation: [appworld_procedure.py](../scripts/appworld_procedure.py).
Method name: `reasoningbank-inspired-structural-v1`.

[ReasoningBank v2](https://arxiv.org/abs/2509.25140v2), Appendix A.1 Figure 9 and
Appendix A.2, motivates at most three concise, non-overlapping items with title,
description, and procedural content from each source trajectory. The current
implementation is a controlled adaptation with substantial differences:

- Acquisition uses the unmodified native full-task agent, with no added memory.
  Every preselected source is retained regardless of its independent task score.
- Export reads only source config, actor-visible trace, and implementation
  identity. Python AST parsing retains API names, keyword argument names,
  control-flow constructs, execution status, and executed API counts. It copies
  no instruction, variable names, literal values, raw code, observation text,
  credentials, entity IDs, answers, or private grader output into extraction input.
- One bounded call per source extracts up to three items, applicability conditions,
  and supporting event IDs. No judge or correctness label is supplied. Event
  execution status is not interpreted as task success. Empty extraction is valid.
  Malformed, overlong, or unbound output stops the campaign without regeneration.
- The bank is static. Retrieval scores source bodies by lexical TF-IDF cosine
  against the current public instruction, using lowercase ASCII words and a
  fixed stop list. It selects all items of one highest-scoring source; ties use
  ascending source ID. Zero overlap or no items means no procedure injection.
  There is no embedding call, target-outcome selection, or online consolidation.

This removes much of the source context and the original success/failure
reflection. It may limit useful experience extraction and lexical recall.
Evidence IDs establish provenance, not the correctness or usefulness of the
generated insight. This pilot is **not a full ReasoningBank reproduction** and
cannot refute ReasoningBank or experience learning if it yields no improvement.
A paper-wide comparison still needs a faithful published memory baseline.

## Intervention And Schedule

[pilot-config.json](pilot-config.json) fixes the proposed prefix, repeats, native
model configuration, and common per-episode limits. It uses the previously
connected `gpt-6.1-sol` Responses/low route; a second backbone is not configured
by this pilot. The model response must have exactly the requested identity before
any returned code is executed. The environment seed is not a provider seed.

NATIVE adds nothing. REMINDER uses the fixed generic text. EXPERIENCE and DOCUMENT
retrieve the exact same body from the same static bank. DOCUMENT and REMINDER use
the same neutral wrapper; EXPERIENCE changes only that wrapper to historical
framing. Advisory text and placement are common. Length is not matched and must
be reported rather than described as controlled.

Injection is transient, once, appended to the final user message of the first
native model request. Native examples, prompt, parser, tools, stopping rules,
and history remain intact. The added material is absent from later requests
unless the agent itself repeats it. A no-match episode remains in its assigned
arm. Delivery receipts do not establish model adoption.

Arm order and task/repeat block order are fixed SHA-256 permutations. Each
episode uses fresh native task state and a distinct neutral experiment name.
Source/target families cannot overlap. Code and upstream native-file hashes are
bound across the campaign and checked before and after episodes.

## Offline Preparation

From the repository root:

```bash
.venv/bin/python -B paper/analysis/run_pilot.py preflight \
  --out paper/pilot-preflight.json --check
```

The [recorded report](pilot-preflight.json) includes the complete deterministic
schedule, source identities, model and caps, extraction-prompt identity, and
implementation hashes. This command only reconstructs and compares JSON; it
opens no environment, scorer, or provider connection. Without `--check`, choose
a new output path.

The sum of all maximum allocations is 1,403 calls and 8,900,000 tokens. These are
worst-case caps, **not expected usage or a spending estimate**. The launcher
reserves a full source/extraction pair or a complete four-arm task/repeat block
against remaining campaign resources before starting it. It may leave an
unfunded suffix explicitly not started; it never runs a cheaper selected arm or
replaces a task because of its result.

## Live Binding

Live execution additionally requires two external JSON files. The environment
file has the four absolute `source`, `root`, `cache`, and `python` paths required
by the [existing native adapter](../docs/appworld-episode.md). Credentials remain
in the named environment variable, not either JSON file.

The funding file must explicitly specify all these fields; nulls below are
placeholders and are rejected by the launcher:

```json
{
  "currency": "USD",
  "max_dollars": null,
  "max_model_calls": null,
  "max_total_tokens": null,
  "wall_seconds": null,
  "input_per_million": null,
  "output_per_million": null,
  "rate_source": ""
}
```

Use verified conservative upper rates for the configured route. Cached inputs
receive no assumed discount; reasoning is inside output usage. Rate estimates
are not a provider invoice. The current session has no specified spending
ceiling or verified rates, so no live funding file has been created.

Once those values are established, the concrete entrypoint is:

```bash
.venv/bin/python -B paper/analysis/run_pilot.py run \
  --environment /path/to/environment.json \
  --funding /path/to/funding.json --out /path/to/new-pilot-run
```

The campaign deadline bounds actor/scorer waits and the extraction transport;
expired campaigns start no subsequent stage. Cancellation can require up to
45 seconds for actor cleanup or 5 seconds for scorer cleanup. Cleanup and final
artifact writing can extend elapsed process time past the work deadline and
are reported. Wall reservations also include a 30-second setup allowance per
episode/request. Provider usage beyond a reserved allowance is retained and
halts further work; an already-sent request cannot be unbilled.

## Receipts And Stops

The runner writes a complete planned schedule before the first episode, an
append-only stage ledger, original configs, raw requests/responses and native
snapshots, source exports, a sealed bank, and a final result including every
not-started entry. No automatic resume, retry, task replacement, or model switch
is implemented. Ordinary task failure and valid budget exhaustion remain
outcomes. Provider, scoring, malformed usage, source validation, code drift, and
other infrastructure failures halt subsequent entries with unknown outcomes
where appropriate. Known partial costs survive missing or malformed responses.

Acquisition and extraction have separate raw cost records. Retrieval CPU time,
injection bytes, execution usage/API counts, bank construction time, and scoring
time are recorded. Injection tokens are included in actual provider input usage;
bytes are not called tokens. Cached/reasoning breakdowns remain unknown when
absent, and unknown total cost is never set to zero. No judge is run. Human labor
and monetary CPU/environment cost remain unmeasured and must be reported as such.
No complete-lifecycle monetary-saving claim is currently supported.

Focused offline and optional native verification commands:

```bash
.venv/bin/python -B -m pytest -q \
  tests/test_appworld_procedure.py tests/test_appworld_episode.py
EGAB_APPWORLD_READINESS_ROOT="$APPWORLD_READINESS" \
  "$APPWORLD_READINESS/.venv/bin/python" -B -m pytest -q \
  tests/test_appworld_native_episode.py
```

The native tests use the already exposed source task, disposable state, scripted
responses, and a socket-denying guard. They test mechanics and independent
scoring; their synthetic usage and task outcomes are not paper pilot results.
