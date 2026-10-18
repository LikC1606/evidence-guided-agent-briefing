# Prior-material analysis paper claim ledger

**Status:** compact main-paper version 2.0  
**Date:** 2026-10-07

This ledger governs `paper/prior_material_analysis.md`. The older
`paper-claim-ledger.md` covers the separate EGAB efficacy manuscript. Detailed
historical diagnostics remain in `docs/effective-prior-conditions-analysis.md`
and the result reports. A shorter main paper does not upgrade a claim.

## Current section map

| Main section | Evidence retained |
|---|---|
| 1, Introduction | C1–C4; decision-boundary fit is an organizing hypothesis |
| 2, Related work | C5–C7; retrieval, feedback, memory, and context placement |
| 3, Decision-boundary fit | C1, C8–C12; target, realization, delivery, utility distinctions |
| 4, Experimental design | C13–C18, C36–C38; four diagnostic cohorts, one supplementary condition-transfer cohort, one continuous-endpoint replication, and denominator rules |
| 5.1, Multi-target transfer | C42–C47; PMLB transfer and same-budget diagnostics |
| 5.2, Target information | C8–C12; mapping × formula factorial and wrong-material control |
| 5.3, Conditional boundary | C13–C17; closed-menu field ablation |
| 5.4, Open-prior fit | C18–C20; boundary-label null |
| 5.5, Competing reports | C21–C27; revision destinations and delivery decomposition |
| 5.6, Continuous endpoint replication | C36–C40; delivery bottleneck and replication boundary |
| 6–9, Implications and limits | C29–C35, C40; EGAB design rules, uncertainty, and scope boundaries |
| Supplement | Historical scientific repair, search, EEG, sensor, and stopped cohorts; no pooled effect |

## Main claims

| ID | Claim | Status | Evidence and safe wording |
|---|---|---|---|
| C1 | Prior material is information supplied before a decision that may change the agent's legal action while preserving alternatives. | proposed definition | Analytical definition in Section 1; distinguish feedback, memory, tools, and oracle information. |
| C2 | A useful organizing hypothesis is `prior gap → decision leverage → executable check → reversible update`. | proposed framework | `docs/effective-prior-conditions-analysis.md`; present as a testable account, not a necessary-and-sufficient law or causal mechanism. |
| C3 | Prior value must separate target agreement, implementation realization, delivery, and endpoint utility. | analytical distinction | Section 3 and the four protocols; invalid outputs and extraction changes remain in planned denominators. |
| C4 | A truthful report can be correct about the evaluated convention yet misaligned with the current target. | supported with boundary | Target-identifiability cohort and reference discriminability audit; do not infer internal trust or anchoring. |
| C5 | Retrieval and external feedback can improve access or correction, subject to relevance, placement, evaluator quality, and context cost. | literature-supported boundary | Lewis et al., ReAct, Reflexion, Self-Refine, CRITIC, RARR; these motivate controls and are not local effect estimates. |
| C6 | Prior experience and workflow memory are established transfer mechanisms; their utility still depends on task fit and delivery. | literature-supported boundary | ExpeL, Agent Workflow Memory, DS-Agent; no novelty claim for memory itself. |
| C7 | Context placement and repository instructions can change agent behavior. | literature-supported boundary | Lost in the Middle, MemGPT, Memory Transfer Learning, AGENTS.md; this paper does not measure internal attention or trust. |
| C8 | In the 96-request mapping × formula factorial, both components produce 12/12 correct mappings for both models. | exploratory information-value result | `prior_information_factorial_analysis.json`; Table 2. This is a constructed omitted-convention task. |
| C9 | Mapping-only and formula-only arms are weaker and asymmetric: DeepSeek 6/12 and 7/12; GLM-Flash 10/12 and 4/12. | exploratory descriptive result | Same JSON and Table 2; lengths and delivery differ, so do not call this a pure single-field causal effect. |
| C10 | No-material target agreement is 1/12 for DeepSeek and 2/12 for GLM-Flash in the factorial. | exploratory descriptive result | Same JSON; a target-identifiability result, not general scientific capability. |
| C11 | Wrong material changes the selected convention: the main wrong arm produces 10/12 inverse mappings for each model and no correct outputs. | exploratory behavioral fingerprint | `hidden_prior_inference.json`; output agreement does not identify anchoring or internal reasoning. |
| C12 | The hidden-prior cohort contains 144 completed planned requests, with calibration kept separate from the 120 main cells. | protocol fact | `hidden_prior_raw/manifest.json`; no new calls are required. |
| C13 | In DeepSeek's closed-menu inapplicable regime, none/action/boundary/full score 14/16, 6/16, 16/16, and 16/16. | exploratory mechanism result | `prior_field_ablation_analysis.md` and arm summary; Table 3. |
| C14 | The +10/16 boundary-over-action contrast is primarily harm prevention; boundary-over-none is only +2/16. | supported local interpretation | Same field-ablation files. Requests are separate generations; contrast is a bundle comparison, not a single-field causal effect. |
| C15 | DeepSeek applicable cells are 16/16 for none, action, boundary, and full, and 15/16 for check. | exploratory ceiling/headroom result | Table 3; check and full are cumulative and the check is not executed. |
| C16 | GLM-Flash is 32/32 in every field-ablation arm. | finite ceiling observation | Table 3; do not call it a model capability ceiling. |
| C17 | The field-ablation cohort contains 320 successful endpoint records from the WestlakeHPC recovery; the earlier 401 attempt is authentication failure. | provenance fact | `prior_field_ablation_raw_westlake_20261004/manifest.json` and result report; do not pool the failed attempt. |
| C18 | In the 352-cell open-prior study, DeepSeek scores none/topical/boundary 15/16, 16/16, 16/16; GLM-Flash scores 16/16 in all three. | exploratory null/ceiling result | `open_prior_fit_inference.json`; Table 4. |
| C19 | Boundary minus topical is zero in both models and formula states. | negative result | Same JSON; merely naming a boundary does not create decision leverage. |
| C20 | The open-prior cohort has 352 responses, 147,199 prompt tokens, and 99,619 completion tokens. | protocol/cost fact | `open_prior_fit_inference.json`; token totals are descriptive service costs. |
| C21 | In inverse target states, source-only/report/report+acceptance current counts are DeepSeek 22/24, 18/24, 20/24 and GLM-Flash 24/24, 0/24, 18/24. | exploratory destination result | `prior_target_identifiability_analysis.json`; Table 5. |
| C22 | In mixed states, DeepSeek current counts are 23/24, 24/24, 23/24 and GLM-Flash 15/24, 1/24, 15/24. | stress-test delivery result | Same JSON and Table 5; mixed candidates are not a clean intervention. |
| C23 | The target-identifiability cohort contains 288 planned calls, 43 length terminations, and 56 primary extraction changes. | protocol/delivery fact | Raw manifest and analysis JSON; no extra budget or code repair was applied. |
| C24 | GLM-Flash inverse report-to-acceptance changes decompose into numerical net +15, invalid-to-current net +3, total +18. | post-hoc delivery decomposition | `prior_delivery_decomposition.json`; separate calls, not a within-run transition. |
| C25 | Reference and component reports discriminate current from competing expectations in all 36 inverse/single task records and 72 public cases. | audit fact | `reference_discriminability_audit.json`; finite public probes, not universal validation. |
| C26 | Acceptance partly restores current behavior but remains below the sufficient source-only baseline in the GLM inverse cohort. | supported local boundary | Table 5 and C21/C24; do not claim that acceptance is generally ineffective. |
| C27 | Invalid, empty, length-terminated, extraction-changed, and transport-unknown records are distinct endpoint classes. | protocol rule | Reconstruction script and all four protocol audits; never convert missingness to zero or success. |
| C28 | The transfer study and four diagnostic cohorts plus the continuous replication are distinct exploratory studies and must not be pooled into one treatment effect. | protocol boundary | Different tasks, schedules, draws, and action menus; Section 4 and limitations. |
| C29 | EGAB should compile the target, alternatives, discriminator, check, update, and cost for each proposed prior. | design implication | Section 6; proposed audit schema, not a validated selector. |
| C30 | A sufficient no-material control and a same-information deterministic policy are necessary comparison points for future prior studies. | design implication | Section 3.3 and Section 7; motivated by local ceilings and historical source-rule results. |
| C31 | The main evidence supports local benefits and failure boundaries, not a universal structured-format advantage. | bounded synthesis | Supported by C8, C13–C19, C21; format and content remain confounded in the current cohorts. |
| C32 | No main study establishes autonomous EGAB improvement, internal anchoring, trust, attention, or harmful obedience. | explicit non-claim | Protocol boundaries, delivery decomposition, and limitations. |
| C33 | The selected arm contrasts have wide finite-sample uncertainty; e.g., DeepSeek inapplicable boundary−action is +0.250 with a descriptive 95% interval of [−0.092, +0.495]. | uncertainty summary | `prior_uncertainty_summary.csv`; intervals are Wilson/Newcombe summaries, not significance tests or pooled effects. |
| C34 | The compact manuscript now includes a conceptual decision-boundary figure and an effect-interval figure. | reproducibility/artifact fact | `paper/figures/decision_boundary_framework.svg`, `paper/figures/prior_effect_intervals.svg`; render manifest reports the current page count and zero overflow. |
| C35 | A top-tier submission still requires validation on multiple real scientific tasks with independent numerical endpoints and same-information policy baselines. | readiness boundary | `docs/prior-top-tier-review-audit-20261007.md`; the PMLB transfer and single Matbench-derived replication are complementary but not sufficient cross-task validation. |
| C36 | The continuous scientific replication under a frozen registration-ready protocol contains 16 planned calls, 9 executable predictors, and complete provenance. | protocol/provenance fact | `docs/prior-real-science-replication-protocol.md`, `docs/prior-real-science-replication-result-20261007.md`, and `completion_audit.json`; all calls are recorded, with no imputed scores. |
| C37 | The same-information deterministic reference reaches public MAE 0.097981 and final MAE 0.087197 on the Matbench-derived bulk-modulus task. | reference-pipeline result | `paper/analysis/results/prior_real_science_replication_raw/reference.json`; this is an information-control artifact, not an agent treatment arm. |
| C38 | Only 1/4 revision draws is common-valid for either B−N or M−N; paired final-MAE deltas are −0.000301 and 0.000000, respectively. | bounded replication result | `analysis.json` and result report; four draws repeat one task and are not independent scientific problems. |
| C39 | Total delivery deltas are zero because branch failures occur in different draws; the best M output is unpaired because its N counterpart is invalid. | delivery interpretation | Same raw analysis; do not treat the unpaired 0.086670 MAE as a material gain. |
| C40 | The earlier single development M−N gain is not reproduced, so the continuous endpoint supports a delivery/realization prerequisite and does not establish general EGAB utility. | bounded synthesis | `docs/prior-real-science-development-result.md` and `docs/prior-real-science-replication-result-20261007.md`; report the cohorts separately and do not pool them. |
| C41 | The first PDEAgent-Bench gate was environment-blocked; the subsequent native runtime and pre-agent task admission enabled a separate completed seven-case screen. The README states CC BY 4.0; no upstream assets are redistributed. | updated admission boundary | Historical gate records remain preserved. `docs/prior-pdeagentbench-runtime-result-20261007.md` and C63-C65 describe the later hardened study, which is separate from the earlier cohorts and official benchmark scores. |
| C41a | The supplementary condition-transfer cohort contains 480 completed cells (40 arm summaries), and its corrected analysis retains delivery validity separately from correctness. | supplementary protocol/provenance fact | `prior_condition_transfer_recovery_47_raw/summary.json` and `paired_analysis.json`; Supplement S4.4 and zero-call reconstruction. |
| C42 | The multi-target transfer cohort contains 288 episodes and 864 planned requests, with 276/288 strict final choices delivered. | protocol/provenance fact | `prior_tabular_transfer_raw/manifest.json` and `analysis.json`; Table 1. |
| C43 | DeepSeek normalized-MAE means are 0.306129 (N), 0.304970 (W), and 0.302568 (F). | finite-corpus endpoint result | `prior_tabular_transfer_raw/analysis.json`; Table 1. These are descriptive dataset-equal means. |
| C44 | Full versus no report is −0.003561, with 5 target wins, 5 ties, and 2 losses; winner-only versus no report is −0.001159, with 4 wins, 6 ties, and 2 losses. | finite-corpus transfer result | `prior-tabular-transfer-result.md` and frozen analysis; Table 1. |
| C45 | DeepSeek first histogram proposals change from 17/48 with no report to 48/48 with either source report. | search-policy observation | `prior-tabular-transfer-result.md` and raw episode records; this does not identify internal anchoring. |
| C46 | The fixed forest/SVR same-budget rule reaches 0.300441, below the full-report agent mean of 0.302568. | deterministic-control result | `prior_tabular_search_diagnostics.json`; Table 1. |
| C47 | The retrospective search-gap decomposition is 0.011854/0.003302 for N, 0.011508/0.002490 for W, 0.010225/0.001370 for F, and 0.006369/0.003099 for the fixed rule. | diagnostic decomposition | `prior_tabular_search_diagnostics.json`; report as retrospective, not causal mediation or a deployable policy. |
| C48 | The 576-cell, four-library code-agent stress test is a complete frozen cohort, but its pass-rate contrasts are not an independent scientific endpoint or a clean prior treatment effect. | supplementary measurement-boundary result | `stage4_analysis_manifest.json`, `stage4_contrasts.csv`, and Supplement S5.0; the cohort is retained to audit interface and output-budget sensitivity. |
| C49 | Parser replay changes the DeepSeek matched-versus-base budget-1 contrast from −4 to +2 net tasks, reversing its sign. | supplementary measurement-boundary result | `stage4_audit_parser_contrasts.csv`; the result licenses an interface-equivalence/replay gate, not a claim about prior content. |
| C50 | GLM-Flash length termination is concentrated in the stress-test validation families and consumes most of the known completion budget in the audited failures. | supplementary measurement-boundary result | `stage4_analysis.md` and `stage4_audit_manifest.json`; treat this as output-budget censoring rather than evidence of prior harm. |
| C51 | In the Matbench-derived scientific screen, the only complete matched revision draw shows M−N = −0.013672 MAE, while a subsequent frozen replication has only one common-valid paired draw and no paired M−N gain. | bounded scientific screen result | `prior-real-science-development-result.md` and `prior-real-science-replication-result-20261007.md`; the development contrast is local and not pooled with the replication. |
| C52 | In the 480-cell condition-transfer cohort, every positive applicable H1−H0 correctness contrast is exactly matched by a delivery contrast; valid delivered programs show no corresponding correctness increase. | supplementary falsification boundary | `prior-condition-transfer-result-20261007.md` and `prior_condition_transfer_recovery_47_raw/paired_analysis.json`; this bounds conditional advice as delivery support in the tested cohort. |
| C53 | The audit separates an identifiable prior gap, an auditable decision change, and endpoint accounting; planned-request policy loss and common-valid scientific quality answer different questions. | bounded synthesis | Synthesis of C3, C31, C38–C40, C48–C52; gate outcomes do not select the primary cohort. Delivery-mediated value can be useful without establishing scientific method quality. |
| C54 | The available EEG assets do not provide a completed, independently scored multi-arm scientific endpoint and therefore are not part of the main estimand or cross-task validation claim. | candidate-admission boundary | `prior_eeg_*` admission, calibration, and transfer manifests plus `prior-real-task-admission-audit-20261007.md`; retain the assets as historical delivery diagnostics only. |
| C55 | Repeated calls, within-pair directions, overlapping windows, and artificial perturbations increase execution volume but do not create independent scientific task families; cross-domain validation requires independently frozen inputs, target population, split, and evaluator. | evaluation-protocol boundary | Section 2.1 evidence-level independence rule; supported by the EEG, condition-transfer, and sensor admission audits. |
| C56 | In the external PMLBmini stress test, verified-policy briefs exceed no-brief summaries, but the contrast with evidence-matched free text is negligible in one campaign and modest in the second; the campaigns reuse block keys and one has a registered-model mismatch. | bounded external representation result | `docs/prior-pmlb-external-endpoint-stress-test-20261007.md` and `paper/analysis/results/top_tier_existing_pmlb_audit/external_stress_summary.json`; retain as separate descriptive runs, not a pooled treatment effect. |
| C57 | Task-level sensitivity over the 12 DeepSeek transfer targets gives F−N = +0.003561 normalized MAE with a descriptive 95% task bootstrap interval of [−0.000272, +0.008070]; fixed forest/SVR minus F is +0.002127 with [−0.014878, +0.015288]. | uncertainty boundary | `paper/analysis/results/prior_tabular_task_sensitivity.json`; task bootstrap and leave-one-task-out ranges are descriptive and do not define a population effect. |
| C58 | The vectorization independent-task pilot passed freezing and opened the public evaluator, but stalled before cohort completion; its partial records are execution-feasibility evidence only. | execution boundary | `docs/prior-vectorization-provider-pilot-result-20261007.md`; do not pool partial arm-round records or report a treatment contrast. |
| C59 | Prior Utility Audit (PUA) is a falsifiable audit contract separating gap, leverage, and endpoint accounting, with planned-request operational value and common-valid scientific quality distinguished. | bounded methodological synthesis | Main Sections 1 and 6; Tables 1–6 and C8–C58 instantiate target repair, policy redirection, harm prevention, misfit, and realization-failure cases. PUA is not a validated universal selector. |
| C60 | Pre-specifying validity does not remove treatment-dependent survivor selection. Common-valid saved generations give a descriptive quality contrast, not automatically an always-valid causal effect; `utility-unresolved` for quality does not suppress the planned-request operational endpoint. | corrected methodological definition | Main Section 2.1, Supplement S1.3, `docs/prior-utility-audit-protocol.md`, and Frangakis and Rubin (2002), Sections 2–3. G1/G2 outcomes do not filter the primary endpoint cohort. |
| C61 | Each Matbench-derived revision contrast has one both-valid, one prior-only valid, one N-only valid, and one neither-valid draw despite equal 2/4 arm delivery. Under a shared operational failure cost, B−N planned-request loss is −0.000478 and M−N is −0.000072, with zero cost slope. | retrospective descriptive endpoint accounting | `paper/analysis/results/prior_validity_selection.json`; manifests, 16 raw request payloads and nine prediction hashes verified. Saved scientific MAEs are used without rescoring. This does not identify a causal scientific effect or independent-task replication. |
| C62 | Equal marginal delivery and identical common-valid quality contrasts can coexist with opposite planned-request policy-loss signs. | constructed analytical witness, not a model result | Supplement S1.3 and `test_prior_validity_selection.py`; 2/4 delivery in both arms and common-valid −0.1 coexist with +0.175 or −0.225 planned loss. This applies established selection accounting rather than introducing a new causal theorem. |
| C63 | A seven-case, four-family PDE screen completed 56/56 requests; N/B/M revision validity is 10/14, 10/14, 11/14. M-N case-equal planned loss is -0.071445178, family-equal loss -0.125014450; nine both-valid pairs contribute only -0.000017459 to all-block loss. | finite descriptive recovery/quality accounting | `artifacts/pde-prior-cross-family-audit-20261007/audit.json`; 893 archived files and all shared-initial prompts verified. Supplement S5.10 and result document disclose ambiguous primary-endpoint hierarchy, strict-envelope failures, task relatedness, and no population inference. |
| C64 | In saved Stokes code, adding only MUMPS to N reproduces original M's field exactly; removing it from M restores PETSc setup failure while the program returns all zero values. | post-hoc local program intervention | `artifacts/pde-prior-stokes-trace-20261007/trace_summary.json` and `artifacts/pde-prior-stokes-backend-probe-20261007/probe_summary.json`; four zero-call executions with original endpoints preserved. This establishes local backend dependence, not prior-content mediation, a prospective deterministic baseline, or general prior superiority. |
| C65 | The PDE screen shows no M-N gain on the shortcut-resistant high-contrast case; eleven delivered M programs contain one explicit KSP-reason call and no implemented refinement comparison in reviewed paths. | local method-realization boundary | `artifacts/pde-prior-cross-family-audit-20261007/cells.json` and source audit in `docs/prior-pde-cross-family-screen-result-20261007.md`. Static calls are not execution traces; generic method advice and written check plans do not establish executed verification. |

## Excluded or supplement-only claims

- Historical DS-1000, PMLB, EEG, scientific-repair, and sensor results are
  retained for audit and stress testing in the supplement. They are not pooled
  with Tables 1–4 and do not establish a common effect.
- A source validation win is not an agent-material gain. The utility-transfer
  source-rule choices and additional populations remain descriptive and are
  not part of the compact main estimand.
- GLM-Flash ceiling cells do not establish an upper bound on model ability.
- The real-science replication has one Matbench-derived task, 9/16 executable programs, and only one common-valid paired draw; it does not establish cross-task generalization or a stable utility effect.
- Separate calls, candidate-state changes, or parser normalization do not
  identify causal transitions.
- Context length, output-budget, interface, and mutable service aliases remain
  possible moderators. The current data do not identify their mechanisms.
- The real-science screen and condition-transfer cohort strengthen task-selection
  and delivery-boundary evidence, but they do not supply the multiple independent
  scientific task families required for a general EGAB efficacy claim.

## Reproducibility

`paper/analysis/reconstruct_paper_evidence.py` reads all main result files,
checks the displayed table rows and frozen source hashes, and writes
`paper/analysis/results/paper_evidence_manifest.json`. It makes zero model
calls, fits, or candidate execution. Exact commands and rendering instructions
are in `paper/REPRODUCING.md`. The zero-call statistical/figure pass is
`paper/analysis/compute_prior_uncertainty.py`, which writes the interval CSV and
regenerates the two main-paper SVGs.
