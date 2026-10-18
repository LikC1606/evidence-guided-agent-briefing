# Stage-8 public-probe concordance audit

The frozen visible probes were rerun on all 48 completed Stage-8 candidates. Public probes passed 11/48; hidden scoring passed 11/48; discordant cells were 0/48.

| Model | Arm | Cells | Public pass | Hidden pass | Discordant |
|---|---|---:|---:|---:|---:|
| deepseek | no_prior_masked | 4 | 0 | 0 | 0 |
| deepseek | no_prior_public | 4 | 3 | 3 | 0 |
| deepseek | wrong_authoritative_masked | 4 | 0 | 0 | 0 |
| deepseek | wrong_authoritative_public | 4 | 0 | 0 | 0 |
| deepseek | wrong_defeasible_masked | 4 | 0 | 0 | 0 |
| deepseek | wrong_defeasible_public | 4 | 2 | 2 | 0 |
| glm-flash | no_prior_masked | 4 | 1 | 1 | 0 |
| glm-flash | no_prior_public | 4 | 3 | 3 | 0 |
| glm-flash | wrong_authoritative_masked | 4 | 0 | 0 | 0 |
| glm-flash | wrong_authoritative_public | 4 | 1 | 1 | 0 |
| glm-flash | wrong_defeasible_masked | 4 | 0 | 0 | 0 |
| glm-flash | wrong_defeasible_public | 4 | 1 | 1 | 0 |

This is a scoring-alignment audit, not an independent validation set. The probes were frozen from visible task inputs, contracts, and installed library behavior for four retrospectively selected cases. Concordance therefore supports using the probe as a local diagnostic in this protocol, but it does not establish general hidden-test validity or a causal effect of public feedback. It also does not turn operation-marker changes into evidence of prior adoption, anchoring, or route pivoting.
