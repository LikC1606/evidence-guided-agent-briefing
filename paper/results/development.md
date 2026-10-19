# Existing Development Evidence

Reconstructed on 2026-10-18 from the fixed October 17 pilot.
These are eight old continuations on two known development tasks, not new results.

| Task | Arm | Correct | Model calls | API calls | Continuation tokens |
| --- | --- | --- | ---: | ---: | ---: |
| `692c77d_2` | NO_MEMORY | 7/7 | 5 | 52 | 60,497 |
| `692c77d_2` | GENERIC_REMINDER | 7/7 | 5 | 49 | 60,258 |
| `692c77d_2` | DOC_STRATEGY | 7/7 | 5 | 46 | 60,540 |
| `692c77d_2` | SOURCE_EXPERIENCE | 7/7 | 6 | 52 | 71,873 |
| `aa8502b_2` | SOURCE_EXPERIENCE | 4/4 | 4 | 16 | 43,611 |
| `aa8502b_2` | DOC_STRATEGY | 4/4 | 4 | 16 | 43,719 |
| `aa8502b_2` | GENERIC_REMINDER | 4/4 | 4 | 16 | 43,628 |
| `aa8502b_2` | NO_MEMORY | 4/4 | 5 | 16 | 54,833 |

## Aggregate Source-Experience Contrasts

Differences are SOURCE_EXPERIENCE minus the reference, summed over the two tasks.

| Reference | Additional correct tasks | Model-call delta | API delta | Token delta |
| --- | ---: | ---: | ---: | ---: |
| NO_MEMORY | +0 | +0 | +0 | +154 |
| GENERIC_REMINDER | +0 | +1 | +3 | +11,598 |
| DOC_STRATEGY | +0 | +1 | +6 | +11,225 |

## Cost And Interpretation

New continuation usage in the original run was 438,959 tokens over 38 model calls.
The observed mean was 54,869.875 tokens per continuation; this is not a forecast of a full task or a new campaign.
Unique original prefixes used 30,975 tokens. Their logical debit across arms was 123,900; it is not new provider spend.
Physical reconstruction added 56 API calls, reported separately.
Acquisition, extraction, retrieval, and currency costs remain unknown.

All tasks passed in all arms. These data establish neither general equivalence nor a transferable benefit.
Test assertions and repeated arms are not independent tasks. No confidence interval or power estimate is inferred here.

Limits:

- Two already inspected tasks, with one same-source-scenario exception
- One sample per task and arm; provider sampling not controlled
- Same-text documentation comparison identifies framing only
- No population inference, power estimate, or complete lifecycle cost
- No new experiment, world, scorer, or provider request

The [JSON record](development.json) binds input and builder hashes. Full reconstruction requires external raw evidence.
