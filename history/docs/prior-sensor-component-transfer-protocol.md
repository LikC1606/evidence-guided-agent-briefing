# MotionSense independent-dataset material-component study

2026-10-06. Freeze this protocol and source hashes before numeric extraction,
reference fitting or new generation. The prior UCI HAR development/official-test
results have been observed. MotionSense is chosen by independently collected
compatible sensors, not by a performance admission threshold.

## Questions and scope

Does the exact UCI method text improve new DeepSeek feature programs on a
separately collected dataset? Are magnitude-only and relation-only materials
similarly useful? Does adding condition/check/fallback text differ from adding
general signal background of comparable length to the exact same method block?

This is a prospective dataset replication and content-comparison study within
activity recognition, not a new domain, invariant algorithm, broad prior-quality
theory or autonomous EGAB evaluation. Use DeepSeek-Flash as the sole model:
its preceding delivery was 19/20 versus GLM's 11/20. This model choice is made
after observing earlier performance and does not support cross-model efficacy.

## Data and fitting

- Pin `mmalekzadeh/motion-sense` commit
  `261cb0d60611a049ab38127738e42cc510ed50f4` and its DeviceMotion archive.
  Keep primary README, repository metadata, source archive hash and ZIP CRC.
- Use all 24 participants and all 15 documented activity trials. Train: 1--12;
  public validation: 13--16; final query: 17--24. No participant overlaps.
  Participant metadata/attitude angles never enter generated programs.
- Read userAcceleration, rotationRate and gravity xyz at the documented 50 Hz.
  Map to the same nine-channel interface as UCI: body acceleration, angular
  velocity, total acceleration (userAcceleration + gravity). iOS upstream
  estimation/filtering is retained; this is not raw-sensor inductive evaluation.
- Remove the first/last 250 time samples in each file to reduce phone handling.
  Form 128-sample windows on stride 128, without overlap. Use at most eight
  evenly spaced eligible window starts per participant/trial. No activity,
  validation score, motion amplitude or final score chooses windows.
- If a documented participant/trial is absent, headers differ, fewer than one
  eligible window remains, or numeric values are nonfinite, stop extraction.
  Never silently exclude a participant, activity, file or window.
- Training stays native. Native and rotated regimes share window records.
  Validation/query rotation seeds 612101/612102: independent proper rotation
  per window, constant through time and common to all three xyz groups.
- Fixed classifier is the unchanged UCI ExtraTrees: 160 trees,
  min_samples_leaf=2, max_features=1.0, random_state=611203, one thread.
  Feature programs have 1--256 columns, arbitrary positive batch size and
  no fitted state. Original AST restrictions, batch-consistency probe,
  CPU/memory/wall limits 90 s/5 GiB/120 s apply. They are not OS isolation.
- Four established reference policies (axis/magnitude/Gram/union) each fit once
  and predict both regimes. Their validation/final scores never select the
  dataset, material or agent program and never enter agent prompts.

## Interventions and complete schedule

Two coordinate regimes, three service draws, one model produce six no-material
initial programs. Each branches into seven revisions sharing identical initial
code and public execution/validation feedback, including failed initial states:

N: no material.
B: exact generic signal background from the frozen UCI runner.
V: magnitude-only physical information, with no temporal vector-angle or
   cross-vector relations.
R: temporal/cross-vector relations, with no recommendation of plain magnitude
   summaries; vector lengths can still occur in cosine denominators.
M: exact full method text from the frozen UCI runner.
C: exact M plus exact UCI applicability/check/fallback module.
P: exact M plus generic signal elaboration with extension character and word
   counts each within 10% of C's extension. It contains no applicability,
   rotation-comparison or fallback advice.

V/R are component-restricted materials, not a literal 2x2 factorial: their
wording/length differ from M. They test text packages, not pure feature
mediation. C/P control for general elaboration approximately, not tokenizer
identity or internal attention. Freeze all material texts and lengths.

Total: six initial plus 42 revisions = 48 scientific calls. Single attempt,
temperature .6, 32,768 completion tokens, normal streaming mode, common 8-MiB
stream limit, 480-second socket timeout, two concurrent requests. Use the
authorized existing credential at `http://47.114.62.223/v1`; never log it.
Shuffle stages with seeds 612103/612104. No API seed/backend immutability is
available. Do not add draws, change mode, retry, repair responses, or alter
extraction/materials after requests begin. Record every started/terminal slot.

## Endpoints, audits and stopping

All final predictions and request states precede query scoring. Query labels
are absent from worker inputs and prompts. Preserve payloads, complete SSE,
usage, source/program/array/prediction hashes and timestamps. Existing shared
state/public-validation permissions stay identical between revision arms.

Primary endpoint: query macro F1 (six activity classes, larger is better).
Prespecified contrasts: M-N and M-B (dataset replication), M-V and M-R
(component packages), C-M and P-M (extensions), C-P (specific extension versus
general elaboration). Report each regime/draw and complete/planned counts;
means only over complete pairs. Never impute missing quality or call a
single-model dataset comparison a general material law. Initial programs are
not interchangeable with N revisions.

Secondary endpoints: public validation, delivery/status/finish reason, feature
count, query participant F1 and wins/ties/losses, usage and rotation-feature
sensitivity. Participants/windows/draws share training; no pooled significance
test, per-window independence assumption or population confidence interval.
Audit saved streams, common branch states, input restrictions, rotation,
source stability and final scores without model requests or refitting.

If a stage is interrupted, a started slot with no saved terminal outcome
cannot be regenerated. Preserve it explicitly and continue only never-started
slots when the original process is authoritatively terminal. Freeze a complete
failure record before forming branch feedback. Never restart because a poll
times out. If credentials/service fail, keep each fixed request outcome and
the remaining schedule visibly unrun; do not change the scientific mode.

Close this cohort after its 48 slots or a recorded stop. Keep nulls, reversals
and incomplete pairs. Integrate only audited results into the main/supplement.
