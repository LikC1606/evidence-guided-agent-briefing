# Fresh GNW Hidden Confirmatory V2 Result

Decision: **support the bounded confirmatory sampled-state prior claim**.

## Execution

Hidden V1 stopped before method evaluation because `case-004` violated the
frozen minimum-regulator condition. V2 replaced the full block and selected the
first pre-registered reserve in every yeast/ecoli/yeast slot; each had exactly
20 source-network regulators. Selection used no method output.

V2 evaluated all 24 public-selected methods on all three hidden networks:

- 72/72 method-case evaluations were valid;
- model calls during hidden evaluation: `0`;
- automatic retries and selective reruns: `0`;
- immutable evaluator SHA-256:
  `d608d4d09ecbf42ae42105914f26c2366d914a2f8ef6c7db8a3cc4e860d57148`.

## Primary Result

| Framework | Hidden Literature-Uniform AUPRC | 95% hierarchical bootstrap interval | Three case effects |
|---|---:|---:|---:|
| DeepScientist | `+0.015810` | `[+0.003363, +0.025053]` | `+0.003082`, `+0.025106`, `+0.019242` |
| AutoResearch | `+0.015816` | `[+0.004569, +0.024477]` | `+0.004465`, `+0.024554`, `+0.018428` |

The equal-framework pooled summary was `+0.015813`, with descriptive interval
`[+0.003898, +0.024755]`. The public effects were `+0.016667` and `+0.016967`,
so the hidden effect retained nearly the same magnitude.

## Causal Strata

| Framework | Shared true | Literature-only true | Shared false |
|---|---:|---:|---:|
| DeepScientist | `+0.000958` | `+0.036237` (`6/6` wins) | `0` |
| AutoResearch | `+0.000160` | `+0.037194` (`6/6` wins) | `0` |

The gain is concentrated in the pre-registered discordant stratum where the
Literature prior samples the mechanism as true and Uniform samples it as false.
Shared-state controls are near zero, which matches the proposed causal
mechanism rather than a general Literature-arm advantage.

Exact method-case sign tests gave 12 wins, 3 losses, and 3 ties in each
framework (`two-sided p=0.035156`; pre-specified greater `p=0.017578`). The
pooled descriptive sign test gave 24 wins, 6 losses, and 6 ties (`two-sided
p=0.001431`). These tests and bootstrap intervals are supplementary; the frozen
primary gate was positivity in both framework-specific weighted estimands with
all methods valid.

## Gate And Boundary

Every frozen gate check passed. This supports a confirmatory claim for the
sampled-state task-start prior on this bounded fresh-GNW block. It does not by
itself establish a universal effect across tasks or network generators, and the
bootstrap interval remains descriptive because there are only three hidden
networks and one shared-false pair per framework.

Canonical artifacts are under
`D:/My work/egab_runs/gnw_fresh_state_hidden_confirmatory_v2_20260730`.
The machine-readable result is `execution/HIDDEN_ANALYSIS.json`.

- Frozen code commit: `923dbae949af5a207d46b62a3107e39bc1e5bb04`.
- Method plan SHA-256: `773d1a65a8a09d59c39a95bcad5429ae24d8d26171f765c295fcf72e6dcd2b27`.
- Analysis SHA-256: `6659acd0519d3dd244d1f124ee78882aec45ec96dcfab7165108d2c1ba04df11`.
