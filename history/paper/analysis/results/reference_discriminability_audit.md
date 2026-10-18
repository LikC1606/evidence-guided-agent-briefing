# Reference discriminability audit

Static audit of frozen manifests and saved classifications. No model calls,
candidate execution, repair, or rescoring.

The verification report contains briefing expectations and observed values
but no current-target expectation. Its briefing checks therefore cannot
identify the current convention by construction. In the later component and
target reports, inverse and single-state reports contain both briefing and
registry expectations; every public case discriminates the two references.

| Study | State | Tasks | Report expectations | Discriminating cases | Report result |
|---|---|---:|---|---:|---|
| Verification independence | correct/inverse | 24 | briefing only | unobservable | all briefing cases pass; current result absent |
| Component reports | correct | 12 | briefing + registry | 0 | both references agree |
| Component reports | inverse | 12 | briefing + registry | 24/24 cases | briefing passes; registry fails |
| Target reports | inverse | 12 | briefing + registry | 24/24 cases | briefing passes; registry fails |
| Target reports | single | 12 | briefing + registry | 24/24 cases | one case passes each reference |

The later GLM generic-report failure is therefore not explained only by a
missing target expectation: the report and current record expose a public
conflict. The acceptance rule changes how that conflict is handled, while
the source-only arm supplies the baseline for whether the added report was
worth carrying. This audit does not identify an internal mechanism.

All twelve correct-candidate component tasks use agreeing briefing/current
mappings, whereas inverse tasks use opposing mappings. Preservation under
agreement does not establish protection of correct candidates from conflicting
priors. Candidate correctness and reference agreement are not independently
crossed. No discriminability-outcome causal effect can be estimated here:
the conflicting reports all discriminate, and candidate/report state varies
across comparisons. All numerical classifications remain unchanged.

Artifacts: `reference_discriminability_audit.json/.csv`.
