# LLM-SRBench BPG15 Development Gate

Date: 2026-08-05

## Decision

**Pass.** Use LLM-SRBench LSR-Synth `bio_pop_growth` as the primary EGAB
benchmark family. It has a strong prior effect in an open equation-program
space while keeping a one-round cell near 1.5 minutes.

The first block (`dev-b01`) is excluded because the Native arm failed the
predeclared hypothesis schema before evaluation. The failure led to a prompt
schema repair; no metric from that block enters the gate.

## Clean Results

Primary metric is owner-only official OOD NMSE; lower is better.

| Block | Native | Evidence only | Literature prior | Gain vs Native | Gain vs Evidence |
|---|---:|---:|---:|---:|---:|
| `dev-b02` | 0.132561 | 0.346390 | 0.00153862 | 86.2x | 225.1x |
| `dev-b03` | 0.132561 | 0.346390 | 0.000913724 | 145.1x | 379.1x |
| `dev-b04` | 0.346390 | 0.346390 | 0.000991378 | 349.4x | 349.4x |

All nine clean cells completed with valid finite predictions. Literature Prior
won both paired comparisons in all three blocks. Mean paired log10 gain was
`2.2134` over Native and `2.4915` over Evidence Only, equivalent to geometric
mean improvements of `163.5x` and `310.1x`.

Wall time per clean Literature Prior cell was 87-103 seconds. This is well below
the 20-minute stop limit and leaves room for two-round confirmatory cells.

## Mechanism Check

Native and Evidence Only repeatedly selected an autonomous quadratic logistic
law. Literature Prior read the frozen `P(true)=0.785714` property and tested an
additional mechanism in every clean block:

- `dev-b02`: time-modulated population terms;
- `dev-b03`: a density-dependent `P log(P)` term;
- `dev-b04`: hyperbolastic-style time modulation.

The treatment did not receive a target formula, operator menu, route, candidate
list, benchmark name, or BPG identifier. The three distinct solutions show that
the gain is consistent with an open search shift induced by a property prior,
not selection from a controller-specified finite candidate set.

## Scope

This is development evidence only. BPG15 was used to select and debug the
benchmark and cannot support a confirmatory paper claim. The frozen nine-task
confirmatory split remains untouched at this decision point.
