# Transport continuation amendment

Recorded before continuation and sealed endpoint access, following the user's
explicit instruction to repair and continue. This supersedes the fail-stop
transport rule for the remaining original cohort; it does not change the
original registration file or claim to be an uninterrupted replication.

The state-conversion recovery committed 235 of 288 slots before the request
for repeat 11, STATIC_CARDS, round 3 timed out. Its archived HTTP 200 SSE
stream lacks both a finish reason and DONE marker. The request was attempted
once; no complete response, candidate, public execution, or precommit exists.
The original failed request, stream, attempts, infrastructure failure, and
both earlier process exits remain unchanged.

The client previously used a 480-second socket timeout. Socket timeout is
not a total request deadline: streaming reads can extend total duration.
The patched provider additionally interrupts the response socket at the
remaining 480-second wall deadline, measured from the request start. Partial
SSE remains archived with its hash; it is never repaired or interpreted as a
complete proposal. The service's interrupted reasoning generation cannot
be repaired locally, and this change does not assert that service availability
has been fixed.

The stalled request consumes its original slot as a delivery failure, with
no replacement request, candidate execution, or incumbent change. The same
rule applies to subsequent transport/envelope failures in every arm. There
are 52 unsent slots left, yielding exactly 288 planned requests including
all delivered-invalid and transport-failed requests. Authentication and
other HTTP errors remain fail-stop. No retries, model switch, output
expansion, prompt edits, or failure-driven extra sampling are introduced.

Resuming requires a hash-bound execution amendment. It permits only the
provider and runner source hashes and explicit wall-deadline metadata to differ from the
original plan. Source material, checker, original plan, schedule, generation
parameters, thresholds, and candidate acceptance rules are verified unchanged.
The amendment is bound into the search artifact manifest and completion
record; the endpoint contract separately binds its recovery record and this
document. The previous state-conversion amendment remains part of the lineage.

Before endpoint access, the follow-up verifies every original immutable file,
completed search/materialization hashes, 288 request records, 288 committed
slots, exactly one attempt per slot, and preserved incumbents for every
transport failure. The original primary contrast and analysis thresholds
remain fixed. Report delivery failures separately and retain every final
incumbent in the planned endpoint denominator. Unknown usage from incomplete
streams remains unknown.

The result is a single-task continuation under disclosed state and transport
amendments, with interrupted wall-clock execution and a changed transport
failure policy. It is exploratory evidence under these execution conditions,
not independent or unamended preregistered confirmation of EGAB efficacy.
