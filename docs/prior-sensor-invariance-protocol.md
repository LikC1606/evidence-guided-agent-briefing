# Sensor-coordinate prior: task admission and development protocol

2026-10-06. A new scientific task family, separate from EEG, materials-property
prediction, fixed-registry model search, and scalar repair. This file is not
evidence that the experiment succeeds. A generated manifest freezes each
stage before its numerical outcomes or model calls.

## Need map and scope

1. Does the source retain participant identifiers and windowed inertial data?
   Official UCI metadata and archive documentation must establish sensor
   semantics, sampling, and participant separation.
2. Does a physically justified representation change the prediction endpoint?
   Fit prespecified axis, magnitude, Gram, and union references on development
   participants. Retain both native and rotated evaluations; do not inspect
   agent outcomes to select a favorable regime.
3. Does decision-relevant prior content improve a competent agent?
   Compare no material, true general signal background, invariant method
   information, and the same method with its applicability/diagnostic module.
   All arms have the complete task, sensor meanings, and public validation.

Rotation-invariant recognition and data augmentation are established methods,
not the claimed novelty. Synthetic coordinate rotations applied to real
recordings are a controlled perturbation, not naturally observed deployment
data. This is feature-program generation with a fixed classifier, not a full
autonomous research agent.

## Data and independent development gate

Use UCI HAR Using Smartphones, dataset 240, including its nine windowed signals,
activity labels, and participant IDs. Preserve the downloaded ZIP, its SHA-256,
the archive CRC check, and source README. Original windows overlap by 50%;
participant-disjoint splits prevent splitting overlapping windows across stages.
No claim of raw-sensor inductive evaluation is made.

Development training participants: 1,3,5,6,7,8,11,14,15,16.
Development validation participants: 17,19,21,22.
Development query participants: 23,25,26,27,28,29,30.
Original test participants are reserved for a later separately frozen study.
No query labels enter a generated-program subprocess or model payload.

Sampling retains every sixth window in each participant/class, beginning with
the first, independently of features or predictions. Use all six classes.
The sampling reduces execution cost; these custom splits are not official
UCI benchmark accuracy.

Native coordinates and rotated coordinates share observations and labels.
Rotated validation/query use one independent proper orthogonal matrix per
window, shared across body acceleration, angular velocity and total
acceleration, and constant within the window. Training stays native.
The validation/query rotations have distinct fixed seeds, 611201/611202.
This removes absolute phone-frame orientation while preserving vector lengths,
relative vector angles, and within-window motion. It does not simulate every
physical consequence of changing phone placement.

Before loading numerical arrays, freeze participants, sampling, rotation
seeds, feature definitions and classifier parameters. Reference programs:
axis statistics, vector-magnitude statistics, within-frame Gram statistics,
and their union. All use the same ExtraTrees classifier (160 trees,
min_samples_leaf=2, max_features=1.0, random_state=611203, n_jobs=1).
Primary score is macro F1; accuracy and class-wise recalls are secondary.
Report all representations in both regimes.

Task admission requires a proper numerical implementation, exact participant
separation, unchanged labels, demonstrated invariance within tolerance, finite
reference outputs, and rotated-query Gram macro F1 at least 0.05 above the
axis-statistics reference. This threshold is fixed before numeric extraction.
Admission is selected-case evidence; development query outcomes cannot become
independent confirmatory results. If the difference is absent, close this
candidate without generating additional favorable splits.

## Optional agent stage, frozen only after task admission

Define build_features(windows), returning a finite two-dimensional array with
one row per input window and at most 256 features. Shape is (n,128,9);
columns are body acceleration xyz, angular velocity xyz, total acceleration
xyz. Gravity is total minus body acceleration. Shared text states 50 Hz,
preprocessing, six activity labels, arbitrary orientation in rotated
deployment, and the unchanged extra-tree downstream classifier.

The task is to construct useful features, not select from a closed menu.
Public feedback evaluates each generated extractor on the same participant
validation split; final query labels remain host-only. No default correct
fallback program is supplied. Feature dimensions and resource rules are common.
Prespecified references are comparators, not agent instructions.

Arms: N no material; B true generic time/frequency signal background; M
rotation-invariant vector/Gram method information; C the exact M block plus
the information-loss caveat and a public rotation-sensitivity check.
The latter is a bundled applicability/check intervention, not a single-field
or internal-reasoning effect. Method and background texts have sources and
recorded lengths. No source scores or query outcomes enter their materials.

Two independent initial generations per model/regime, then four shared-state
revisions per initial program: 2 models x 2 regimes x 2 draws x (1+4)=40
planned requests. Initial code and public feedback are identical across
revision arms. Use DeepSeek-Flash and GLM-Flash at the existing 47 gateway,
temperature .6, streaming, 32768 tokens, one attempt, at most two workers.
All payloads freeze before their stage. No output-specific retry, method
rescue, outcome-based expansion, or changing subjects after scores.
This stage is not considered registered until its manifest exists.

Retain invalid, empty, truncated, stream-limit and execution outcomes separately.
Endpoint contrasts use complete pairs and report missingness without imputation.
Report per model/regime/draw before averaging; shared participants and draws
are not independent task replication. Do not call this cohort top-tier proof.
Independent task families and a fixed held-out content-construction rule
would still be required for the full paper objective.
