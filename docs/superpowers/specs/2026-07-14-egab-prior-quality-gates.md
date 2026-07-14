# EGAB Prior-Quality Gates

> Superseded for main experiments by
> `2026-07-14-egab-open-hypothesis-prior-reranking.md`. The candidate-injection
> protocol below is retained only to explain the negative route-domination
> pilot and must not be used for new counted runs.

## Motivation

The preregistered static replication on `opt-for-pinns-optimizer-selection`
failed: two complete paired blocks produced a mean final-best utility delta of
`-0.0379265`, with zero positive blocks. The failure analysis identified three
pre-treatment defects rather than a need for more online belief updates:

1. An NNCG claim was exposed although NNCG was absent from the target interface.
2. Five weakly separated claims were exposed together on every round.
3. A claim-linked experiment could change unrelated dimensions and still reach
   the model-based attribution audit.

## Minimal Contract

Each dynamic task contract declares:

- `available_capabilities`: canonical actions the public task interface exposes.
- `protected_edit_markers`: exact editable-code markers that claims may freeze.

Each compiled claim declares:

- `required_capabilities`: actions required to execute the claimed mechanism.
- `intervention_dimension`: the one primary mechanism the claim changes.
- `forbidden_edit_markers`: a non-empty subset of the task's protected markers.

The compiler rejects missing quality metadata and markers not declared by the
task contract. The local database still retains claims whose capabilities are
unavailable, but packet construction excludes them for that target task.

## Packet Policy

Each treatment round exposes at most two claims. Selection is deterministic:

1. Remove claims whose required capabilities are unavailable.
2. Rank remaining claims by task applicability, then claim ID.
3. Select the highest-ranked claims with distinct intervention dimensions.
4. Fill a remaining slot by rank only when fewer than two dimensions exist.

If no claim is feasible, packet construction fails before any downstream model
call instead of creating an empty treatment condition.

This is a bounded prior over feasible interventions, not a forced route. The
downstream agent still generates two native hypotheses before seeing the packet
and compares them with one claim-linked candidate.

## Edit Guard

A claim-linked candidate must copy its `intervention_dimension` and
`forbidden_edit_markers` exactly from the selected packet claim. The controller
checks this binding before execution is accepted. Attribution preflight then
scans changed diff lines case-insensitively; any forbidden marker makes the
round non-attributable with `claim_edit_guard_violated` before the control model
is invoked.

The model audit remains useful for semantic registration-versus-diff judgment,
but it no longer owns checks that can be decided deterministically.

## Bayesian Interpretation

Let the retrieved claim prior be `p(h | E, T)`. The capability gate conditions
the support on the executable action set `A(T)`:

`p_F(h | E, T) proportional to p(h | E, T) * I[R(h) subseteq A(T)]`.

The two-claim packet is a deterministic finite communication budget over this
feasible support. Intervention-dimension diversity prevents redundant mass from
occupying both packet slots. Edit guards preserve the intended likelihood test
by rejecting executions that alter variables declared fixed by the claim.

No online posterior update is needed to justify these gates. They repair the
initial prior's support and the identifiability of its downstream test.

## Verification

- Full repository suite: `917 passed, 2 skipped`.
- Real opt-for-pinns claims, screened in memory with the target capability set:
  selected `C001` (`optimizer_family_staging`) and `C005`
  (`optimizer_switch_timing`).
- `C003` was excluded because `optimizer:nncg` was unavailable.
- A synthetic `num_layers` change against the C005 guard was rejected before
  model audit.

## Next Experiment Gate

Do not reuse the frozen replication package because its hashes bind the old
five-claim protocol. Before a new paired pilot:

1. Regenerate the opt-for-pinns prior package with capability and guard metadata.
2. Freeze new package and arm hashes.
3. Run an offline package/packet/guard smoke test.
4. Preregister one small `NATIVE` versus quality-gated `STATIC_EGAB` paired
   pilot. Do not add dynamic updating unless the repaired static prior first
   shows a credible signal.
