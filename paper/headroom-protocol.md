# Headroom Study Protocol (2026-10-20)

This replaces the four-arm AppWorld question as the paper's primary question.

## Question

Does the gain from source-derived procedural experience depend on the baseline
agent's headroom? Earlier development runs (AppWorld, ScienceWorld v3 with
persistent public history) found no correctness gain over an intact native
agent, while related work (IBM AppWorld memory sizing; MemDelta) reports gains
mainly for weaker or unsaturated agents without isolating headroom from model
identity. We manipulate headroom within one model and hold the experience text
fixed.

## Design

- Environment: ScienceWorld 1.3.0, no simplifications, six task types (boil,
  measure-melting-point-unknown-substance, grow-fruit,
  inclined-plane-determine-angle, inclined-plane-friction-unnamed-surfaces,
  mendelian-genetics-unknown-plant).
- Targets: two test variations per type never used by an earlier experiment,
  ordered by `sha256("20261020:<task>:<variation>")` before any run (12 targets).
- Model: `deepseek-flash`, thinking enabled, reasoning effort low,
  temperature 0, 32768 output tokens; one episode per cell, no restarts.
- Headroom levels (host strength, identical for all arms within a level):
  - `weak`: receipts-only history (thought/action/observation/score), no demonstration.
  - `mid`: receipts-only history plus one independent training demonstration.
  - `strong`: persistent public look/inventory history plus the demonstration.
- Arms: `baseline` (empty bank), `raw` (same source bank, raw format), `egab`
  (same source bank, compact format). The bank and demonstration come from
  disjoint training variations and are byte-identical across levels.
- Budget per episode: 250 calls, 2M tokens, 5400 s wall. Total 108 episodes.

## Outcomes

- Primary: per level, paired best-native-score gain and success gain of
  `egab` and `raw` over `baseline`, against the level's baseline headroom
  (100 minus mean baseline best score).
- Anytime: best score within 20/40/80/150/250 calls.
- Cost: input, reasoning and visible output tokens per arm and level.

## Interpretation Limits

Twelve targets with one episode per cell detect only large effects. Provider
nondeterminism is not controlled. Headroom is induced by weakening the host,
which may differ from headroom caused by a weaker model; a second model is the
planned follow-up if a level-dependent gain appears.

Raw data, frozen configuration and pins live in the external research directory
`scienceworld-headroom-20261020/`.
