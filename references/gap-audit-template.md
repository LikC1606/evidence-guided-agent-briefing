# Gap Audit Template

Run the gap audit after the evidence registry and coverage matrix exist, but before writing the reviewed memo.
The goal is to expose weak support before synthesis hides it.

## Required checks

### unanswered critical questions

- List `must_answer_for_downstream = yes` questions whose `closure_status` is still `open`.

### single-source support

- Flag strong recommendations or claims backed by only one retained source.

### stale evidence

- Flag questions where the retained evidence lacks a recent source or recency sweep.

### no negative-evidence coverage

- Flag buckets with only supportive evidence and no limitation or contradiction sweep.

### benchmark mismatch

- Flag route or metric recommendations backed by weak benchmark alignment.

### metric mismatch

- Flag recommendations whose supporting evidence uses non-comparable metrics.

### unsupported route recommendations

- Flag route suggestions that do not meet the stated sufficiency rule.

### unresolved contradiction clusters

- Flag questions with conflicting evidence that remain unresolved or unqualified.
