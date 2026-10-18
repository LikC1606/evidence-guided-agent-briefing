# Evidence and measurement limits for the cost-kernel pilot

Date: 2026-10-05. Supplement to the frozen protocol; no prompts, model calls,
references, tolerances or raw scores are changed by this note.

The narrow literature need is to distinguish an existing reusable-procedure
mechanism from a possible new contribution about useful and harmful transfer.
The direct source read was [Voyager](https://arxiv.org/html/2305.16291), arXiv
2305.16291v2, sections 2.2 and 3 and Table 2. The skill's search helper could
not start because its fitz dependency is missing; reading the author's public
paper directly supplied the evidence. No dependency was installed.

**E, read body:** the paper describes committing successfully verified programs
to a skill library. Its generalization section states that the library is also
usable by AutoGPT; Table 2 reports successful trials and prompting iterations
for unseen tasks, including an AutoGPT-with-library condition. The table
caption explicitly says fewer prompting iterations indicate greater efficiency.
The study concerns Minecraft exploration and task completion, not scientific
NumPy kernels or the present condition intervention.

**I, inference:** procedural reuse and source-to-target efficiency are established
research ideas, so the pilot must not claim either as its novelty. A possible
contribution would need evidence about which material preserves useful speed
while handling changed premises, beyond native discovery and generic review.
Reading this paper alone does not establish a literature-wide gap.

**E, local audit:** all three source procedures passed independent source and
applicable-target references, and failed every inapplicable input. Guarded
programs passed both regimes. The ten scorer fixtures and forbidden-open check
also passed. These correctness observations remain independent of model outputs.

**Measurement problem:** post-freeze baseline-versus-itself timing produced
ratios 1.029 for range_count, 0.995 for group_mean, and **0.039 for
squared_distance**. The last ratio compares identical algorithms, not different
methods. Individual distance timings also vary by orders of magnitude. See
`paper/analysis/results/prior_cost_kernels_raw/timing_identity_diagnostic.json`.

The squared-distance wall-time endpoint is therefore **quarantined**: its raw
timings and nominal speed classifications remain reproducibility artifacts,
but they cannot substantiate source speedup or material efficiency. Its
correctness endpoint remains usable. The other two identity checks are useful
diagnostics, not proof that all their future timing comparisons are noise-free;
near-threshold 1.5x differences should remain tentative. No program is recalled
or resampled to correct timing.

The distance source avoids constructing the initial candidate's N x M x D
difference tensor. This is a structural workspace difference visible in the
code, not a measured peak-memory or end-to-end latency result. It does not
rescue the failed timing endpoint. A stable held-out performance study would
need to freeze improved measurement procedures before new calls.

The frozen 36-call queue continues unchanged. Reports must keep delivery,
numerical correctness, reliable execution cost and generation cost separate.
Source-method eligibility, agent use, and net practical value are three distinct
claims; evidence for one does not establish the other two.
