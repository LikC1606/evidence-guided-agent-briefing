# Audit arm: diagnostic, three variants, and the genetics batch

Date: 2026-10-21. Follows `PILOT-RESULT.md` (contradiction-based revocation inert).

## Diagnostic: all three confirmed breaks are evidence-free commitments

The three egab breaks in the confirm batch (s008 r2, s009 r0, s009 r1) all
committed a final answer **without ever observing the queried flower trait**:

- s009 r0: egab never saw a color word; baseline s009 r0 saw
  "a medium blue flower" and answered "focus on blue box" correctly.
- s008 r2: egab saw no flower; baseline s008 r2 succeeded.

So the failure is not "the experience contradicts reality"; it is "the agent
answers while the evidence does not exist yet".

## The audit rule (deterministic, zero extra calls in the prompt-only variant)

- Parse the goal: `whether <trait> flower <property> is dominant or recessive`.
- Count observations containing `<trait> ... flower` (regex excludes
  "flower pot" false positives; two separate observations required).
- While the count is < 2, append to the prompt:
  "EVIDENCE AUDIT (blocking): ... fewer than two separate observations show a
  <trait> flower. Every 'focus on' action commits an answer, so do not use one
  yet; use 'look at' on plants in the reproducing stage..."

## Three variants and what happened

| variant | s008 r2 | s009 r0 | s009 r1 | note |
| --- | --- | --- | --- | --- |
| v1 prompt audit, no gate | fixed (success) | failed (focused a plant) | fixed | 2/3 |
| v2 deterministic hard gate (focus→look) + two-sighting | failed (answered blue after two "medium red flower" sightings) | fixed | fixed | 2/3, different cells |
| v3 LLM commit judge (block unsupported focus) | `agent_invalid_output` at step 101 | thrashing at 113 steps, score 23, killed | — | too unstable |

What the variants show:

1. The prompt-only audit recovers two of the three breaks at zero extra calls,
   but the s009 r0 model used "focus on <plant>" as a de-facto answer (the
   wording "do not focus on a box" left that loophole).
2. The deterministic gate closes that loophole, but s008 then answers from two
   sightings of "medium red flower" — a wrong dominance inference, not a
   missing-evidence problem; the presence heuristic cannot see the difference.
3. An LLM judge correctly flags the s008 answer as unsupported in a single
   offline call ("Only medium phenotypes were observed; no parent-offspring
   comparison..."), but putting it in the loop drove the model into invalid
   output and wandering.

## Batch now running

`run-genetics/`: 5 genetics targets (h050, h051, s007, s008, s009) × 3 repeats
× {egab, audit}, prompt-only variant, 30 episodes. Baselines are historical
(same bank bytes): s007 FSS, s008 FFS, s009 SSF, h050 SSF, h051 SSS.

Pre-registered readout (decided before the run):

- Unit: (target, repeat); break = baseline success and arm failure;
  rescue = baseline failure and arm success.
- Primary: break count on the 10 baseline-solvable cells, egab vs audit.
- Secondary: rescue count on the 5 baseline-fail cells; steps and tokens.
- No significance claim on 15 cells/arm; this is an effect estimate for
  deciding whether a larger batch is worth it.

## Honest expectation

The prompt-only audit is an evidence-discipline nudge, not a verifier. It cannot
fix wrong inferences from real evidence (s008 pattern), and it can be ignored
(s009 r0 pattern). The batch will tell us the size of the effect; if it is
small, the honest output is the diagnostic paper (three mechanism attempts +
the evidence-free-commitment taxonomy), not a fourth mechanism.
