# S19 `feedback_posfmt` - S9 diagnostics + explicit format retry (held-out, R=3)

Same 3 models x 12 problems / 85 sub-steps as the canonical ladder. The arm is S9
(`pos_feedback`) with `FORMAT_RETRY` prepended to the repair message whenever the previous reply
did not compile (`_compiles`). Data: `plan/egab-crossmodel-20261007/s19/{model}/runs_feedback_posfmt.jsonl`.

| arm | steps | step% |
|-----|------:|------:|
| base | 113/255 | 44.3% |
| feedback_diag (S3) | 139/255 | 54.5% |
| feedback_pos (S9) | 136/255 | 53.3% |
| feedback_posfmt (S19) | 142/255 | 55.7% |

vs base +29 (36/7, p<1e-4); vs S3 +3 (p=0.72); vs S9 +6 (p=0.43).

Per model: glm-flash 37->53, deepseek 37->42, Qwen 39->47.

Nominal best pooled number, but not separable from S3/S9 and driven by one model: the same
non-replication pattern as S14. See SURVEY.md Part VIII.7.
