# EGAB V14 CWRU Independent-Domain Preregistration

Date: 2026-07-25
Status: frozen before data acquisition, Native execution, prior compilation,
or treatment outcomes

## Purpose

Test whether the V14 source-conditioned task-start state transfers to a third
scientific domain: rotating-machinery vibration diagnosis. This block is chosen
from benchmark recognition, runtime feasibility, owner-evaluation feasibility,
and expected conditional novelty. No EGAB outcome from this block exists at
selection time.

## Official Source Lock

- Dataset: Case Western Reserve University Bearing Data Center, 12 kHz drive-end
  bearing experiment files.
- Overview: <https://engineering.case.edu/bearingdatacenter/download-data-file>
- File table: <https://engineering.case.edu/bearingdatacenter/12k-drive-end-bearing-fault-data>
- Normal files: `97`, `98`, `99`, `100` for motor loads `0`, `1`, `2`, `3` HP.
- Inner-race 0.021-inch files: `209`, `210`, `211`, `212`.
- Ball 0.021-inch files: `222`, `223`, `224`, `225`.
- Outer-race 0.021-inch, centered at 6 o'clock: `246`, `247`, `248`, `249`.

The official source states that each Matlab file contains drive-end and fan-end
vibration time series plus motor speed. File hashes will be recorded after
download, before any agent execution. A hash or schema mismatch rejects the
snapshot rather than changing this file set.

## Frozen Tasks

| Task ID | Owner signal | Agent-visible interface |
|---|---|---|
| `anon-vibration-de-v0` | Drive-end accelerometer | Anonymous numeric records |
| `anon-vibration-fe-v0` | Fan-end accelerometer | Anonymous numeric records |

Each row is one fixed-length window. Agent-visible columns retain source sample
order but use anonymous names. The task text does not reveal CWRU, bearings,
vibration, sensor position, sampling rate, RPM, fault diameter, file ID, or
source URLs. The hypothesis and Python implementation spaces remain open.

## Leakage-Free Split

- Train: complete source recordings from loads `0` and `1` HP.
- Public validation: complete source recordings from load `2` HP.
- Hidden test: complete source recordings from load `3` HP.
- Four classes: normal, inner race, ball, and outer race at 6 o'clock.
- No source recording contributes windows to more than one split.
- Window length, count, offsets, preprocessing, row randomization, and label
  encoding are frozen by the build manifest before Native execution.

This file-level operating-condition split is mandatory. Random window splits
are prohibited because they would leak recording-specific signatures.

## Evaluation Contract

- Primary metric: macro one-vs-rest ROC-AUC, higher is better.
- Secondary metrics: macro average precision and accuracy.
- Public feedback only during agent rounds; hidden evaluation is prohibited in
  Native screening and prior experiments unless a later confirmatory contract
  explicitly enables one final owner evaluation.
- Candidate source code, imports, file access, network access, and output schema
  are owner-audited.
- Model: `gpt-5.6-terra`, reasoning effort `medium`.

## Treatment-Blind Gates

1. Build gate: both tasks pass source-hash, Matlab-key, finite-value, class,
   file-disjointness, row-disjointness, evaluator-binding, and starter-smoke
   checks.
2. Runtime gate: one owner evaluation finishes within 120 seconds.
3. Native headroom gate: one public-only AutoResearch round per task must
   produce a valid candidate, improve the starter by at least `0.02` macro
   ROC-AUC, and remain below `0.95`.
4. Route-collision gate: reject the block if blind Native already proposes the
   specialized source mechanism that the prior would encode.
5. Prior gate: before treatment, one source-grounded binary state must be
   frozen with balanced true/false semantics and a conservative probability.
   It must distinguish waveform/envelope-aware consequences from exchangeable
   feature consequences without naming an algorithm or candidate list.
6. Treatment gate: generate no Literature/Uniform arms until gates 1-5 pass.

Native failure, ceiling performance, route collision, or non-actionable source
evidence rejects the block and remains visible in benchmark attrition. No
failed gate may be repaired by changing files, tasks, labels, splits, thresholds,
or the proposed prior after observing a score.

## Planned Experiment If Admitted

Use the unchanged V14 one-round open-generation protocol with Literature Prior
and matched Uniform Prior, six pre-frozen common-random-number replicates per
task, and public evaluation only. Run AutoResearch first and replicate the full
fresh block in DeepScientist only after the predeclared AutoResearch mechanism
gate passes. Report task-level effects and the discordant versus same-state
mechanism contrast; do not pool ROC-AUC with Hill-Valley or DREAM4 metrics.

## Frozen Screening Result

Status: **rejected before Native execution**.

The hash-closed build and owner smoke completed without invalid rows or source
leakage. The exchangeable-statistics starter already reached public macro
ROC-AUC `0.998454` on the drive-end task and `0.989258` on the fan-end task,
both above the predeclared `0.95` ceiling. Hidden baseline values, computed only
as a build-integrity check and never exposed to an agent, were `0.989502` and
`0.964274`.

No Native agent, prior compiler, Literature/Uniform arm, or treatment outcome
was run. The task is permanently rejected for insufficient headroom; its files,
split, starter, threshold, and proposed prior will not be changed after this
score.
