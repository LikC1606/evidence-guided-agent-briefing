# ReasoningBank Baseline Parity

Status: source-context preparation implemented offline; **no complete AppWorld
ReasoningBank baseline or prospective result yet**. The structural pilot remains
reproducible under its original configuration and preflight. It is an information
ablation candidate, not the published baseline for the main paper.

## Evidence And Implementation Decision

The comparison uses [paper v2](https://arxiv.org/abs/2509.25140v2), Appendix
A.1-A.2, and the locally inspected author repository at
`ed80611788292ea739f1effd31f16c53823b8a0d`.
These materials support the method description, not efficacy in AppWorld.

| Component | Paper / author implementation | Structural pilot | New source-context component |
| --- | --- | --- | --- |
| Source input | Query and trajectory; SWE uses non-system messages with public execution feedback | API/argument names and control structure only | Query, public supervisor, native-visible assistant/code, complete returned execution feedback |
| Outcome signal | Same-backbone model judge | None | Prepares same-backbone judge input; strictly collects `success` / `fail` |
| Extraction | Different successful/failed reflection prompts; up to three title/description/content items | One outcome-free JSON prompt | Reuses unchanged author prompt constants with explicit AppWorld qualifications; three-field Markdown, up to three items |
| Decoding | Judge temperature zero, extractor one | Responses/low, no original-temperature claim | Records zero/one as intent; no transport or provider support verified |
| Retrieval | Source-query dense embeddings, cosine top-one source, all its items | Memory-body TF-IDF versus current query | Not implemented |
| Presentation | System memory retained throughout execution; explicit per-step consideration | First request only, final user message | Not implemented |
| Accumulation | Append after each task; later queries can retrieve earlier experience | Fixed source bank | No bank or online accumulation implemented |
| Correctness evaluation | Task evaluation is distinct from model-generated memory labels | Separate native scorer | Private score/result files excluded from preparation and collection |

Author-code locators (links identify the inspected commit):

- [WebArena extraction](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/WebArena/induce_memory.py#L123):
  default autoeval labels, source query plus think/action history, optional judge
  explanation, success/failure prompts. It does not simply supply every raw
  observation to the extractor.
- [SWE actual entrypoint](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/third_party/src/minisweagent/run/extra/swebench.py#L227):
  non-system conversation, model judge, branched extraction, and append. Its
  judge asks for `success` / `fail` without a private SWE test-grader label.
  The standalone SWE `memory/induce_memory.py` is not this execution path.
- [WebArena retrieval](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/WebArena/memory_management.py#L172):
  raw source-query cache and an instruction-prefixed current-query embedding,
  Gemini embedding with 3,072 dimensions, normalized similarity. The
  [launcher](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/WebArena/run.py#L175)
  selects one source and all its items.
- [WebArena agent](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/WebArena/agents/legacy/agent.py#L130)
  adds system memory at each action; the
  [SWE agent](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/third_party/src/minisweagent/agents/default.py#L71)
  retains it in its initial system message.
- The [active WebArena judge](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/WebArena/autoeval/evaluator.py#L18)
  imports `autoeval.prompts`. Its
  [strictness rules](https://github.com/google-research/reasoning-bank/blob/ed80611788292ea739f1effd31f16c53823b8a0d/WebArena/autoeval/prompts.py#L121)
  add completeness, grounding, and correct-target checks beyond the v2 paper
  prompt. The AppWorld judge is an explicitly rewritten prompt, not either
  WebArena prompt copied verbatim.

Retaining query/feedback and branched reflection is a design inference from
these sources. It does not establish that this adaptation will improve tasks.
Even after retrieval and persistent presentation are restored, a fixed-source
study should be called **ReasoningBank-AppWorld (frozen-source adaptation)**.
Full sequential ReasoningBank needs a separate online-accumulation comparison.
MaTTS is an optional extension, not a requirement of the basic baseline.

## Offline Source Preparation

Implementation: [appworld_source_memory.py](../scripts/appworld_source_memory.py).
Method identity: `reasoningbank-appworld-source-context-v1`.
It does not import or execute the author's clients or AppWorld runtime.

```bash
.venv/bin/python -B -m scripts.appworld_source_memory prepare-judge \
  --run-dir /path/to/saved-native-development-source \
  --output /path/to/new-judge-packet.json

.venv/bin/python -B -m scripts.appworld_source_memory prepare-extraction \
  --prepared /path/to/new-judge-packet.json \
  --response /path/to/saved-judge-response.json \
  --output /path/to/new-extraction-packet.json

.venv/bin/python -B -m scripts.appworld_source_memory collect \
  --prepared /path/to/new-extraction-packet.json \
  --response /path/to/saved-extraction-response.json \
  --output /path/to/new-candidates.json
```

All three commands are offline and refuse to overwrite output. The latter two
require an externally saved raw Chat Completions or Responses JSON response,
the same returned model identity as the source actor, completed output, and
consistent provider usage. A malformed judgment is rejected rather than mapped
to failure. Both outcome branches retain the source, and `NONE` retains an empty
extraction. Fixtures exercise the full chain; no real judge/extractor response
has been collected. Responses are not authenticated provider receipts: the
component cannot verify their delivery, decoding, or actual cost. Packets keep
`transport_verified=false`; a funded transport must bind the actual requests
before these artifacts become experimental evidence.

Preparation reads an explicit allowlist: source config, public task, actor
summary, operation trace, implementation identity, adapter snapshot (or its
hash-checked recovered copy), and saved model requests/responses. It checks a
closed untreated live train-development source, consecutive calls, and the
native default first-Python-block parser's agreement with executed code. Text
discarded after that first block and non-visible response reasoning are omitted.
It retains every returned feedback entry, including the final one; it does not
reconstruct hidden state or invent a final verification. Initial native examples
and duplicated request histories are not mixed into the source trajectory.

The actor summary is used for eligibility, never as the correctness label.
`score.json`, `episode.json`, evaluator outputs, and private task databases are
not opened or passed to either model. Source metadata and hashes stay outside
the model messages. Recorded upstream implementation hashes are retained as
archive provenance; preparation does not revalidate a live upstream checkout.

Credential discovery covers structured sensitive API fields, literal Python
assignments/arguments, quoted sensitive fields in task text and feedback, and
Bearer/Basic headers. Identified values and escaped forms receive consistent
placeholders across query, code, and feedback. Short values, unsafe lexical
inspection, and collisions with code identifiers or fields stop preparation
for explicit sanitization. This is targeted masking, not a universal secret or
personal-data detector. Other task names, IDs, observations, and answers remain
in source context so extraction can use their relationships. The prompt asks
for their removal from transferable memory; candidates still require review
for source-specific leakage, support, applicability, and judge reliability.
They are not automatically admitted to the structural bank or target agent.

The packets bind source bytes, code, judge response, and extraction response
with SHA-256. Collection rejects changed source/code or malformed item output.
These hashes support local provenance, not the scientific validity of a memory.

## Next Experimental Gate

Before the main pilot, complete source-query semantic retrieval, persistent
system presentation with matched four-arm placement, and request/usage binding
for judge and extraction. Freeze those changes as a new plan and recalculate
the campaign budget, including judge and embedding costs. The current
[structural preflight](pilot-preflight.json) and its maximum allocations apply
only to the old structural design. The source-context component changes none
of its configuration or hashes. Funding, rates, provider decoding support, and
prospective performance remain unresolved.
