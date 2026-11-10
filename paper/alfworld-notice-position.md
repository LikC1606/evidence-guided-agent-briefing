# Where the collaboration notice goes (claim record, updated 2026-10-27)

Small-paper candidate. One claim, one instrument, nine frozen campaigns that
all share the same 24 receipt slots. This note records the claim, the evidence
table, the controls that survive, and what must not be claimed.
Interpretation corrected 2026-11-10; frozen counts and reported test values are
unchanged. The campaigns establish a development-set failure pattern, not an
isolated causal effect of notice placement.

**Separate follow-up, 2026-11-10:** the
[controlled 36-target study](results/notice-position-control-20261110.md) now
holds the controller fixed and finds front 23/36 versus tail 0/36
(+63.89 points, exact p = 2.384185791015625e-7). This supports placement as an
intervention in that fixed setup. Front versus no notice is 23/36 versus 22/36
(secondary p = 1), so collaboration benefit remains unestablished. The new
study is separate from the historical counts and exploratory analyses below.

**Same-task replication, completed 2026-11-11:** the
[14B follow-up](results/notice-position-replication-14b-20261111.md) retains the
same controller, tasks, schedule and budgets, replacing both actor and helper
with the pinned Qwen2.5-14B model. Absent/front/tail succeeded on 21/36,
22/36 and 2/36; front minus tail is +55.56 points, exact p =
1.0967254638671875e-5, 95% task interval [38.89, 72.22] points. This reproduces
the direction on the same tasks within the Qwen2.5 family. Front minus absent
remains p = 1 and five front episodes never acted. The two models do not
provide 72 independent tasks or establish a safe, useful collaboration method.
Historical claims and limitations below still refer to their original campaigns.

## Abstract

Nine design revisions compared optional-tool notices at different positions in
a pinned 7B ReAct actor's prompt. Front/absent revisions had success rates close
to the shared baseline; revisions with an opening notice at the generation
boundary showed large losses. Pooled descriptively over the eight placement
campaigns, 3 of 36 episodes carrying an opening notice succeeded, against 42 of
60 that did not (nominal one-sided Fisher p = 1.3e-9), and in the worst revision
10 of 12 episodes took zero environment steps. The campaigns reuse tasks and
also differ in actor implementation, so this pooled test is not independent
confirmation of a placement effect. A menu-wording change shifted the observed
failure mode from thought loops toward question loops. Ending episodes at the
request ceiling reduced calls without improving success; it did not test
recovery with asking disabled and execution allowed to continue. All 216
episodes (9 campaigns × 24 receipt slots) are recomputed from receipts without
a single model call.

## Claim

In these frozen development campaigns, revisions that append an opening
optional-collaboration notice after the native transcript and immediately before
its `>` continuation marker show severe losses in environment actions and
success. Front/absent revisions stay closer to the shared baseline. Because the
actor class also changes across layouts, these results identify a failure
pattern in the tested integrations; they do not isolate placement as its sole
cause. Both thought-loop and question-loop revisions lose against baseline.

Two qualifications, both measured:

- The observed **mode** changes with the named continuation in one comparison. rev5
  is rev4 with a single clause deleted from the notice; think turns fell 241 → 6
  while ask turns rose 4 → 292. "The `think:` token causes the collapse" is
  therefore not a sufficient explanation: collapse also occurs without it.
- Opening exposure is associated with larger damage in these revisions. v6, v7 and v11 also put
  instruction text at the boundary, but only once an exchange exists, and they
  stay at 7–9/12. Each of v6, v7 and v11 had exactly five episodes that
  received a boundary notice later in the episode, and two succeeded in each
  campaign (6/15). Exposure timing was not randomized, and the later-exposure
  group is selected by prior behavior, so this does not show that damage
  requires the first call.
  Pooled over the eight placement campaigns (the ceiling follow-up is excluded
  here as a host-policy switch), episodes whose first actor call carried the
  boundary notice won 3/36 against 42/60 for every other episode
  (nominal one-sided Fisher p = 1.3e-9; descriptive pooling of repeated tasks).

The claim is limited to the observed interface failure pattern in the pinned
`Qwen/Qwen2.5-7B-Instruct`. It does not establish the EGAB tool's usefulness,
collaboration quality or a general placement mechanism.

## Instrument

12 previously exposed ALFWorld `valid_seen` tasks, paired arms
(`react_baseline`, `react_egab`), one greedy pass, seed 20261022, frozen budgets
(`max_actor_calls 29`, 45 generation calls/episode, 4500 generated tokens,
`egab_max_requests 4`, 900 s/episode). Weights, tasks, seeds and stated budgets
are fixed; the actor implementation and prompt layout change across revisions,
and the ceiling follow-up additionally changes the stopping policy.
Baseline traces, prompts and raw outputs are byte-identical across all nine
campaigns and across each campaign's own `plan.json`. This rules out observed
baseline drift, but does not isolate the treatment-side layout from controller
changes.

## Evidence

Paired exact McNemar, 12 pairs per row.

| layout | campaign | baseline | egab | W | L | ties | p |
| --- | --- | --- | --- | --- | --- | --- | --- |
| absent | v7 | 9/12 | 9/12 | 0 | 0 | 12 | 1.000 |
| absent | v11 | 9/12 | 9/12 | 0 | 0 | 12 | 1.000 |
| front | v2 | 9/12 | 8/12 | 1 | 2 | 9 | 1.000 |
| front | v6 | 9/12 | 9/12 | 1 | 1 | 10 | 1.000 |
| front | rev3 | 9/12 | 7/12 | 1 | 3 | 8 | 0.625 |
| tail | rev1 | 9/12 | 1/12 | 1 | 9 | 2 | 0.0215 |
| tail | rev4 | 9/12 | 2/12 | 0 | 7 | 5 | 0.0156 |
| tail | rev5 | 9/12 | 0/12 | 0 | 9 | 3 | 0.0039 |
| ceiling | rev5+ceiling | 9/12 | 0/12 | 0 | 9 | 3 | 0.0039 |

Descriptive pooling: absent W 0 / L 0 (nominal p = 1.00); front W 3 / L 6 (p = 0.508);
tail W 1 / L 25 (p = 8.0e-7); new-actor subset rev4+rev5 W 0 / L 16 (p = 3.1e-5).
These calculations reuse the same tasks and baseline trajectories across
revisions; their p-values must not be read as tests on independent new tasks.
The `rev5+ceiling` row is a host-policy switch layered on rev5, so it is
reported on its own row and kept out of the placement pooled contrasts and the
first-call Fisher test.

Task-matched front-versus-tail, per task over three campaigns each: front
out-succeeds tail on 9 of 12 tasks and loses on none, sign test p = 0.0039;
pooled egab successes 24/36 versus 3/36. This respects task matching but remains
exploratory and does not remove the actor-class confound.

Behavioural observations, actor outputs over all 12 egab episodes:

| layout | actor calls | think | ask | env actions | env steps |
| --- | --- | --- | --- | --- | --- |
| baseline | 225 | 45 | 0 | 180 | 182 |
| absent v7 | 229 | 50 | 0 | 179 | 173 |
| absent v11 | 226 | 53 | 0 | 173 | 169 |
| front v2 | 224 | 47 | 0 | 177 | 179 |
| front v6 | 222 | 47 | 0 | 175 | 177 |
| front rev3 | 237 | 58 | 0 | 179 | 182 |
| tail rev1 | 329 | 197 | 4 | 128 | 132 |
| tail rev4 | 314 | 241 | 4 | 69 | 69 |
| tail rev5 | 348 | 6 | 292 | 50 | 50 |
| ceiling rev5+ceiling | 112 | 5 | 57 | 50 | 50 |

Every non-tail cell sits at 169–182 environment steps. The rev4 and rev5 tail
cells sit at 69 and 50, and 10 of the 12 rev5 episodes executed **zero** environment steps;
the ceiling run reproduces that exactly while cutting ask turns from 292 to 57.

## The single-switch experiment (rev5)

rev5 is rev4 with exactly one clause deleted from the tail notice:
`` `think: <reasoning>`, `` and the `one of: ` prefix that introduced the
three-way menu. Nothing else differs — same source snapshot apart from that
string, same schedule, same seeds, same budgets, same weights, and the revision-5
`plan.json` differs from revision 4 only in `campaign`,
`collaboration_interface_revision` and `egab_notice_text`.

Outcome: success fell from 2/12 to 0/12 (W 0, L 9, p = 0.0039 for the paired
test against the shared baseline), while the actor's mode flipped from a
thought loop to a question loop: think 241 → 6, ask 4 → 292. This supports a
wording-sensitive mode change in this controlled revision pair; it does not
isolate why both revisions lose success. The claim that the `` `think:` `` menu
token is necessary for collapse is falsified by this run and is retired.

## The request-ceiling follow-up (rev5 + ceiling, 2026-10-27)

rev5's actors kept emitting `ask_egab:` after the four-request ceiling: 293
attempts against 48 deliveries and 245 refusals.
`alfworld-collaboration-rev5-ceiling-20261027` tests the cost of stopping at the
request ceiling. Its `plan.json` differs from rev5's only in `campaign`,
`egab_hard_request_ceiling` (`false` → `true`) and the benchmark source hash;
tasks, seed, schedule, budgets, weights and the revision-5 notice text are
identical, and its zero-model-call preflight records are byte-identical to rev5's.

| frozen identity | SHA256 |
| --- | --- |
| plan `plan.json` | `16e7e2a092d0b20822dc73220410d0f32d89b654136551072dbf5c839aa0b894` |
| snapshot `source/scripts/benchmark_alfworld.py` | `765c6ed342d4c51ed5e26efa94e72216de14fbf6ebaa0a23bf35f3d1d0dac36a` |
| recomputed `run/analysis.json` | `44a2a1bcc8692b4d6ee7e176b1b6dcfb4139ef5a82917fb74f7c01faf17c6b6d` |
| launcher `runtime.sh` | `36c6f68e82bca3cffe37087b6d9948a499b2c688b98184af059de5c7080dc760` |

With the ceiling on, the episode ends at the first ask emitted after four
deliveries instead of recording a refusal. The costs fall exactly as designed:
48 attempts for 48 deliveries, **zero** refusals, ask turns 292 → 57, actor
calls 348 → 112. Success does not move: **0/12** again (W 0 / L 9 / T 3 against
the shared baseline, p = 0.0039), ten of twelve episodes end at
`request_ceiling_reached` with zero environment steps, and the two that do act
spend their 29 actor calls and stop on `actor_call_limit` at 25 steps. The hard
ceiling directly terminates the episode, so there is no opportunity to observe
post-ceiling recovery. It establishes a cost reduction, not whether the actor
would resume environment actions if asking were disabled while execution continued.

## Where this sits

Position sensitivity in language models is well established, but mostly
as a *content-recall* or *judgment* effect measured on a single response. Liu et
al. (TACL 2023) show accuracy peaks when relevant text sits at the start or end
of a long context; Sclar et al. (ICLR 2024) show formatting alone moves accuracy
by tens of points; Chen et al. (ICML 2024) show permuting premise order costs
over 30% on deductive reasoning; Jaffe et al. (2026) show non-sequential
instruction ordering costs up to 72%. All of these measure whether one answer is
right, with no loop, no observation stream, and no arm that has to keep acting.

The one agent-side result with the same shape is Rashidi (2026), where an
injected payload's *depth* inside a ReAct tool sequence decides whether it takes
effect at all — 60% at the first position, 0% from the fourth. The early-exposure
association here motivates a related question, but the present revisions do not
isolate timing. The candidate contribution concerns benign intended functionality
and persistent thought/question loops measured through task execution. Whether
placement causes that behavior requires a fixed-controller follow-up.

The practical consequence for anyone building memory- or advice-augmented
agents — ReasoningBank (ICLR 2026) and the rest of that line insert retrieved
material into the running prompt — is to validate the complete insertion
interface using environment actions and task success. The present observations
motivate isolating insertion position from controller changes; they do not yet
establish a general causal rule for that position.

## Honest limitations

- Twelve previously exposed `valid_seen` tasks, one greedy pass per cell. This
  is a development-only instrument; it is not an unseen-test claim.
- One model, one benchmark, one prompt family. No transfer claim.
- The nine campaigns are a sequence of design revisions, not a pre-registered
  factorial. The tail cells also differ from the front/absent cells in the
  actor class that serves them. The new-actor subset (rev4, rev5) isolates a
  wording change, not front-versus-tail placement. Within rev4, the two episodes
  that never exchanged a message give 2/2 successes versus 0/10 in the ten that
  did (nominal one-sided Fisher p = 0.0152). This post-treatment behavior subgroup
  is not a randomized internal control.
- rev5 needed a documented analysis repair. Its actors keep emitting
  `ask_egab:` after the four-request ceiling — 293 attempts against 48 delivered
  requests across the campaign, 245 replies refused with
  `status: "request_limit"` — so the frozen revision-4 bound
  (`assert row["egab_requests"] <= min(max_actor_calls, egab_max_requests)`)
  rejected the receipts. The bound was wrong, not the data: a refused ask still
  costs an actor turn, so attempts are bounded by `max_actor_calls` and only
  deliveries by `egab_max_requests`. `analyze()` now asserts the two separately
  and rev5 has an `analysis.json` (sha `8b22dd68...`) recomputed from the
  untouched receipts. Re-running the patched analyzer over rev4 reproduces its
  frozen `analysis.json` byte for byte, and rev1/v2/v6/v7/v11/rev3 reproduce
  their published p-values, so nothing previously reported moves. The unbounded
  asking is itself part of the reported failure mode. The missing runtime bound
  is now a named plan key, `egab_hard_request_ceiling` (default `false`), which
  stops the episode with `request_ceiling_reached` instead of letting the actor
  spend turns on refused asks.
  `alfworld-collaboration-rev5-ceiling-20261027` reruns revision 5 with only
  `egab_hard_request_ceiling` flipped to `true` (byte-identical preflight) and
  the EGAB arm still scores **0/12** against the baseline's 9/12 (paired
  W0/L9/T3, exact McNemar p = 0.00390625). The ceiling does exactly what it
  promises on cost — exactly 4 deliveries per episode, zero refusals, 9.33 vs
  18.75 mean actor calls — but ten of twelve EGAB episodes end at
  `request_ceiling_reached` with **zero environment steps** (the other two
  spend 25 steps and die on `actor_call_limit`). This confirms truncation of
  wasted calls. Because the episode stops, it does not answer whether disabling
  asking and allowing further execution would restore action or success.
- The claim says nothing about whether EGAB's advice is good. Advice content was
  audited clean in v6/v11 and the collapse appears in episodes whose advice was
  never delivered.

## Reproduction

`paper/analysis/alfworld_notice_position.py` rebuilds every number above from
the nine campaigns' receipts, standard library only. It verifies each frozen
plan, source snapshot and `analysis.json` digest first, refuses to write into an
existing output directory, and exits non-zero when a published row drifts:

The nine campaign records are now bundled under
[`artifacts/research-records`](../experiments/README.md); use that directory as
`<campaign-root>`. The selected frozen files retain their original bytes.

```
/usr/bin/python3 -I paper/analysis/alfworld_notice_position.py \
    --root <campaign-root> --out paper/results --check
```

Committed output: [recomputed table](results/alfworld-notice-position.md) and
[JSON record](results/alfworld-notice-position.json).

## Not claimed

EGAB improves ALFWorld success (dead: rev4 was a significant loss). A
collaboration notice placed at the boundary is a safe default (false). The
collapse reproduces on any instruction-following model (untested). Token or
wall-clock savings attributable to collaboration (none measured). Placement
alone causes the observed loss, damage requires opening exposure, or the actor
cannot recover after the ask channel closes (not isolated by these experiments).

## References

- Chen, Chi, Wang, Zhou. Premise Order Matters in Reasoning with Large Language
  Models. ICML 2024. <https://arxiv.org/abs/2402.08939>
- Jaffe, Reicin, Choi. RIFT: Reordered Instruction Following Testbed. 2026.
  <https://arxiv.org/abs/2601.18924>
- Liu, Lin, Hewitt, Paranjape, Bevilacqua, Petroni, Liang. Lost in the Middle:
  How Language Models Use Long Contexts. TACL 2023.
  <https://arxiv.org/abs/2307.03172>
- Ouyang et al. ReasoningBank: Scaling Agent Self-Evolving with Reasoning
  Memory. ICLR 2026. <https://arxiv.org/abs/2509.25140>
- Park, Im, Kwon. Selective Critique for Cost-Aware LLM Agents in Long-Horizon
  Decision Making. NeurIPS 2026. <https://arxiv.org/abs/2610.07335>
- Rashidi. Depth-Dependent Indirect Prompt Injection in Tool-Calling ReAct
  Agents. 2026. <https://arxiv.org/abs/2605.30686>
- Sclar, Choi, Tsvetkov, Suhr. Quantifying Language Models' Sensitivity to
  Spurious Features in Prompt Design. ICLR 2024.
  <https://arxiv.org/abs/2310.11324>
- Shridhar, Yuan, Côté, Bisk, Trischler, Hausknecht. ALFWorld: Aligning Text and
  Embodied Environments for Interactive Learning. ICLR 2021.
  <https://arxiv.org/abs/2010.03768>
- Yang et al. Qwen2.5 Technical Report. 2024. <https://arxiv.org/abs/2412.15115>
- Yao, Zhao, Yu, Du, Shafran, Narasimhan, Cao. ReAct: Synergizing Reasoning and
  Acting in Language Models. ICLR 2023. <https://arxiv.org/abs/2210.03629>
