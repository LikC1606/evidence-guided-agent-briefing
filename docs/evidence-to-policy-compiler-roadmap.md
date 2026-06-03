# Evidence-to-Policy Compiler Roadmap

Date: 2026-05-29

## Goal

Upgrade EGAB from an evidence-guided briefing tool into a research contribution: an Evidence-to-Policy Compiler for auditable research agents.

The key shift is from “the agent receives a better document” to “retrieved and reviewed evidence is compiled into verifiable execution policy that controls downstream agent behavior under isolated experimental arms.”

## Research Claim

EGAB should be positioned as a compiler that transforms:

```text
task context + retrieved evidence + reviewed memo
    -> policy_ir.json + agent_brief.md + isolated arm artifacts
    -> controlled downstream research-agent execution
```

The research claim is not endpoint superiority by default. The primary claim is improved auditability, controllability, evidence grounding, and valid-run curation. Endpoint gains are secondary and must be shown with matched downstream runs.

## Work Plan

### Phase 1: Method Formalization

Deliverables:

- Define the Evidence-to-Policy compilation problem.
- Specify inputs, outputs, invariants, and threat model.
- Define the compiler stages from evidence to policy IR.
- Clarify how policy differs from free-text brief.

Output file:

- `docs/evidence-to-policy-compiler.md`

### Phase 2: Policy IR Semantics

Deliverables:

- Define each `policy_ir.json` field in paper-facing language.
- Separate route priors, evidence links, risk controls, claim boundaries, abstention, and generated-artifact pointers.
- State what verifier checks and what it intentionally does not check.

Code/doc targets:

- `schemas/policy_ir.schema.json`
- `scripts/verify_policy_ir_artifacts.py`
- `docs/evidence-to-policy-compiler.md`

### Phase 3: Mechanism Metrics

Deliverables:

- Add paper-facing definitions for process metrics:
  - route adoption rate
  - invalid proposal rate
  - repeat failure rate
  - evidence-grounding fidelity
  - claim-boundary violation rate
  - artifact contamination rate
  - time-to-valid-candidate
- Explain why these are primary mechanism metrics and endpoint scores are downstream consequences.

Code/doc targets:

- `scripts/aggregate_process_metrics.py`
- `scripts/curate_valid_runs.py`
- `docs/quickstart.md`
- `docs/evidence-to-policy-compiler.md`

### Phase 4: Stronger Ablation Protocol

Deliverables:

- Make the core ablation explicit:
  - `NO_BRIEF`
  - `FREE_TEXT_BRIEF`
  - `VERIFIED_POLICY_BRIEF`
  - `IRRELEVANT_BRIEF`
  - optional `SEARCH_ONLY`
- Define matched-seed, equal-budget, no-history-contamination requirements.
- Require reporting both process and endpoint metrics.
- Implement optional diagnostic arm protocol recording, artifact generation, and verifier checks for `IRRELEVANT_BRIEF` and `SEARCH_ONLY`.

Code/doc targets:

- `scripts/generate_experiment_protocol.py`
- `scripts/generate_arm_artifacts.py`
- `docs/ablation-workflow.md`

### Phase 5: Cross-Task Evidence

Deliverables:

- Run at least three task families:
  - language-model or nanoGPT-style optimization
  - non-LM classification task
  - structured scientific / molecular / protein task
- Report per-task and pooled matched-seed results.
- Include negative or mixed results instead of only cherry-picked endpoint wins.

Output targets:

- `experiment_report.json`
- `experiment_report.md`
- paper tables and figures

## Success Criteria

The project becomes paper-strong when it can show:

- Policy IR changes agent behavior more reliably than free text alone.
- Artifact isolation prevents control/treatment contamination.
- Mechanism metrics improve even when endpoint gains are mixed.
- Endpoint claims, if made, are supported by matched-seed comparisons.
- The same compiler abstraction works across multiple task families.

## Immediate Next Step

Use the diagnostic-arm protocol block in new mechanism ablations, then run matched downstream evaluations only after protocol, artifact, and verifier contracts agree.
