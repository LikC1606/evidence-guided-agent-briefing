# EGAB V14 UCI HAR Independent-Domain Preregistration

Date: 2026-07-25
Status: frozen before data acquisition, baseline scoring, Native execution,
prior compilation, or treatment outcomes

## Purpose

Screen a recognized third-domain benchmark for the unchanged V14 task-start
prior mechanism. The domain is wearable inertial sensing rather than tabular
shape classification or gene-network inference. This is the final new fast
benchmark screen in the current campaign; if it fails admission, benchmark
search stops and returns to a route decision.

## Official Source Lock

- Dataset: UCI Human Activity Recognition Using Smartphones, dataset ID 240.
- Dataset page: <https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones>
- DOI: <https://doi.org/10.24432/C54S4K>
- Archive: `human+activity+recognition+using+smartphones.zip` from the UCI
  dataset page.

The official source describes 30 subjects, six daily activities, waist-mounted
smartphone accelerometer and gyroscope signals sampled at 50 Hz, and fixed
2.56-second windows of 128 readings. The archive hash and required member hashes
will be frozen after download and before any score or agent call.

## Frozen Tasks

| Task ID | Owner signal | Agent-visible interface |
|---|---|---|
| `anon-inertial-acc-v0` | Three-axis body acceleration windows | Anonymous numeric records |
| `anon-inertial-gyro-v0` | Three-axis angular-velocity windows | Anonymous numeric records |

For each task, the three source axes are concatenated in a fixed owner-known
order and columns are renamed anonymously. Activity labels are encoded as
integers `0..5`. The task text does not reveal UCI HAR, smartphones, activities,
subjects, inertial sensors, axes, sampling rate, window duration, source member
names, or URLs. The hypothesis and Python implementation spaces remain open.

## Frozen Subject Split

- Train subjects: `1,3,5,6,7,8,11,14,15,16,17,19,21,22,23,25`.
- Public validation subjects: `26,27,28,29,30`.
- Hidden test subjects: the official test subjects
  `2,4,9,10,12,13,18,20,24`.
- Every source window remains in exactly one split.
- No subject contributes records to more than one split.
- Original 128-sample order within each axis is preserved.

Changing subjects, rows, labels, task views, or thresholds after a score is
prohibited.

## Evaluation Contract

- Primary metric: macro one-vs-rest ROC-AUC, higher is better.
- Secondary metrics: macro average precision and accuracy.
- Starter: one fixed standardized multinomial linear classifier over the
  anonymous raw columns.
- Public feedback only during agent rounds; hidden evaluation is prohibited in
  Native screening and prior experiments unless a later confirmatory contract
  explicitly enables one final owner evaluation.
- Candidate source code, imports, file access, network access, output schema,
  source-member identity, and evaluator hash are owner-audited.
- Model: `gpt-5.6-terra`, reasoning effort `medium`.

## Treatment-Blind Gates

1. Build gate: archive/member hashes, source schema, subject sets, row coverage,
   subject disjointness, class coverage, finite values, evaluator binding, and
   starter smoke all pass.
2. Runtime gate: one owner evaluation finishes within 120 seconds.
3. Baseline gate: reject before Native if either public starter macro ROC-AUC is
   at or above `0.95`.
4. Native headroom gate: one public-only AutoResearch round per task must yield
   a valid candidate, improve the starter by at least `0.02`, and remain below
   `0.95`.
5. Route-collision gate: reject if blind Native already proposes the specialized
   source mechanism intended for the prior.
6. Prior gate: freeze one source-grounded binary state with balanced true/false
   semantics and a conservative probability before treatment. The state may
   distinguish ordered multiaxial periodic/postural signal consequences from
   exchangeable-feature consequences, but may not name an algorithm or provide
   a candidate list.
7. Treatment gate: generate no Literature/Uniform arm until gates 1-6 pass.

Any rejection remains visible. No failed gate may be repaired by modifying the
benchmark after observing its score.

## Planned Experiment If Admitted

Use the unchanged V14 one-round open-generation protocol with Literature Prior
and matched Uniform Prior, six pre-frozen common-random-number replicates per
task, and public evaluation only. AutoResearch runs first. A fresh
DeepScientist block is allowed only after the predeclared AutoResearch mechanism
gate passes. Report task-level effects and discordant versus same-state effects;
do not pool metrics across domains.

## Frozen Pilot Result

Status: **mechanism gate failed; full treatment block and DeepScientist replication not authorized**.

The first clean discordant Acc pair produced public macro ROC-AUC `0.965014`
for Literature Prior and `0.972152` for Uniform Prior, a paired candidate delta
of `-0.007138`. The sampled state changed the open hypothesis in the intended
direction, but the source-conditioned signal summary did not beat the generic
raw-coordinate ExtraTrees hypothesis.

The Gyro pair was not estimable. The Literature candidate preserved the frozen
signal mechanism but contained a runtime reshape error and is invalid. The
Uniform cell generated a valid frozen hypothesis but stopped on a tool-audit
false positive after Codex attempted an alternate read-only skill path. Neither
cell is used as efficacy evidence and neither is retried under the frozen V2
contract.

The controller now rejects evaluator payloads that explicitly report
`status != ok` or `submission_valid=false`, and its read-only audit recognizes
the exact alternate Codex skill-resolution path. These post-pilot repairs pass
`77` relevant tests. They do not alter or rescue the frozen pilot result.
