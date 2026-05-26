# Compile Rules

Use this file when turning reviewed literature outputs into `agent_context.md`.

## Source priority

Use these sources in order:

1. verified paper evidence
2. edited `literature_review_brief.md`
3. `human_review_decisions.md`
4. retained `paper_notes/`
5. raw search artifacts

If a human edit conflicts with verified evidence, preserve the conflict explicitly instead of silently overwriting it.

## Compilation rules

- keep only information that changes downstream decisions
- convert prose recommendations into ranked actions where possible
- surface prohibitions explicitly
- preserve important uncertainty as risks or checks
- convert "interesting ideas" into either:
  - approved route
  - low-priority route
  - open risk

## What to extract

Extract at minimum:

- task framing
- baseline ranking
- key reusable mechanisms
- evaluation constraints
- data usage constraints
- experiment order
- must-run checks
- high-risk assumptions

## What to drop

Drop:

- long historical framing
- repeated paper summaries
- generic praise
- interesting but non-actionable side observations

## Provenance discipline

When the compiled context makes a strong recommendation, it should be traceable to:

- one or more retained papers
- or a human review decision

Do not invent certainty during compilation.
