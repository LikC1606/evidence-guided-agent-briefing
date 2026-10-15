# Prior-material evidence summary

This is a submission-oriented index of the evidence used by the analytical
paper. Rows classify the intervention by the decision mechanism it can affect;
they do not pool estimates across cohorts. Counts retain the source study's
denominator and endpoint definition. The final two columns state the supported
claim boundary so that a positive local contrast is not read as a general EGAB
effect.

| Mechanism | Study | Material or intervention | Key observation | Supported reading |
|---|---|---|---|---|
| Knowledge deficit | Information-deficit cohort | Explicit correct convention | 12/12 for both models versus 1/12 without material; same-domain 0/12 and 2/12 | Explicit task specification can repair an omitted decision rule in the constructed setting. |
| Knowledge deficit | Component split | Mapping and formula definitions | Mapping-only 6/12 and 10/12; definition-only 7/12 and 4/12; both 12/12 | A useful prior preserves the unresolved convention and its operational definitions. |
| Verification | Verification independence | Independent current specification | Inverse seeds: 12/12 DeepSeek and 8/12 GLM; briefing checks alone 0/12 | Verification must point to the current target; passing checks can certify the wrong target. |
| Reference salience | Equal-evidence summary | Current-target versus briefing-target highlight | GLM 10/12 or 8/12 versus 2/12 or 1/12 across placements; DeepSeek mixed | Presentation can change which visible reference is applied, with model dependence. |
| Wrong target | Target identifiability | Conflicting report plus generic review | GLM single-state current 1/24 versus 15/24 source; 19/24 replies invalid | Truthful competing material can redirect or suppress a candidate. |
| Delivery | Target identifiability and decomposition | Current-task acceptance rule | GLM single-state 15/24 versus 1/24 generic; +14 splits into 3 numerical and 11 invalid-to-current changes | Acceptance criteria can locally reduce conflict, but endpoint gains include availability. |
| Delivery | Repeatability audit | Repeated acceptance prompts | GLM gains in both cohorts for 7/12 identities; four-generation current delivery 2/12 versus 10/12 source | Repeated local improvement is compatible with unreliable target delivery. |
| Baseline | Field ablation | Conditional advice | DeepSeek 16/16 conditional versus 6/16 unqualified and 14/16 no material; GLM 32/32 | Applicability can prevent losses; it is not evidence of general capability gain. |
| Baseline and interface | Stage-4 expansion | Library-matched material and wrapper replay | Matched prior had no stable gain; wrapper removal rescued 60/340 DeepSeek failures | Topical match and structured delivery must be separated from output-interface effects. |

The complete row-level data are in
`prior_material_evidence_summary.csv`; the broader historical matrix remains in
`effective_prior_evidence_matrix.csv`.
