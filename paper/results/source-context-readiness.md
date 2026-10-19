# Source-Context Preparation: 2026-10-18

The [offline component](../../scripts/appworld_source_memory.py) now prepares
public-source model judging and success/failure extraction. It addresses the
missing task and execution-feedback input identified in the
[published-baseline comparison](../reasoningbank-parity.md). It is not connected
to the structural pilot's bank, retrieval, target-agent injection, or launcher.

Verification performed:

- 281 focused offline tests passed, plus 15 subtests: 46 new source-context
  checks, 11 existing FIRE component tests, and the existing 224 related
  AppWorld checks. No FIRE evaluation manifest was opened; those FIRE tests
  use disposable fixtures.
- Coverage includes both reflection branches; strict judge labels; returned
  model identity and usage; unchanged source/code binding; malformed or empty
  memory; private-score exclusion; native parser agreement and discarded
  suffixes; task-only credentials; escaped/numeric credentials; Basic headers;
  identifier/field collisions; and no-overwrite CLI operation.
- Independent read-only review found two masking defects (task-text discovery
  and replacement collisions). Both were fixed and rechecked with regression
  tests. The final review found no further delivery-blocking issue within scope.
- The existing structural preflight still reconstructs with plan SHA-256
  `cd8e230bbe529977615d7e018ff21fa73c674bec57550baa006720e3517a5631`.
  Its model/call/token allocations have not been reused for the new design.

One previously exposed train source, `692c77d_1`, was prepared using only its
saved public artifacts. The final external `source-context-v2/judge-prepared.json`
contains seven steps, 22,435 characters of masked execution feedback, and 3,610
characters of native-visible assistant output. Three identified credential
values were replaced at 48 occurrences across the exported context. Source
code, task relations, and complete feedback remain available for extraction;
discarded native response suffixes and private reasoning do not.

Final preparation identities:

```text
method: reasoningbank-appworld-source-context-v1
packet_sha256: 0764db2d401ec4a7b30b8254d815a2095e75db3ef91ac03bf6caea9bab4d84af
appworld_source_memory.py: e488205a40916fcc3e5199889c60814bf5e69ba6712d6bac5972f3d76b00cb42
```

The earlier external v1 preparation is superseded; its recorded code identity
no longer passes current collection validation. The raw source archive was not
modified. Absolute raw-data paths and source task contents remain external,
so this report is not a self-contained replication package.

No model request, environment, or scorer was started. No private `score.json`
or `episode.json`, held-out FIRE record, or held-out OS record was read. The
success/failure and collection paths were exercised with clearly synthetic
fixture responses, not a real source label or real extracted experience.
`transport_verified=false` and candidate `needs_review` remain explicit.

Semantic source-query retrieval, persistent system memory, bound live requests,
provider decoding support, and a new costed/funded plan remain before the next
prospective experiment. None of these mechanical checks establishes a task
performance benefit or a reliable judge/extractor.
