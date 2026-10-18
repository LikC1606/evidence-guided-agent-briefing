# Streamed operational-record EEG transfer

2026-10-06. New subject pair Sub09/Sub10 and final query block test indices
72:96. This cohort follows one successful synthetic stream-delivery probe
(122.79 s, complete SSE termination and valid execution) and is separate from
the stopped Sub07/Sub08 non-stream cohort. The probe is interface evidence, not
scientific efficacy or a guarantee of future delivery.

Use the operational-record factorial exactly as registered for the preceding
cohort: N no material, B condition record, I implementation conventions, D
calibration/degree-of-use record, ID both. One initial state per direction,
shared public feedback, then five frozen revisions per direction. Maximum12
scientific requests, early stop if both initial programs fail, one attempt each,
no retries or model switching. All branches retain delivery and endpoint
failures separately.

Train indices0:384, validation384:512, public calibration test0:24, final
queries72:96, nested source regimes4/12/80 with seed611100, target truth the
80-repeat query mean. Acquire 32-MiB training and128-MiB test prefixes, verify
numeric preambles and finite complete rows; full archive SHA/CRC remain
unverified. Subject images recur across subjects and upstream MVNN uses both
partitions, so this is not fully inductive raw-EEG or independent-dataset proof.

Use `fit_predict` and resource/static rules from the operational protocol. The
selected model is deepseek-flash. Every scientific request uses the same
streaming transport: `stream=true`, `stream_options.include_usage=true`,
temperature.6, max_tokens32768, normal mode and480-second timeout. Retain each
SSE event and relative timing, with2-MiB bounded response and64-KiB line limits;
require `[DONE]` for a complete reply. Missing usage is unreported. No final
target enters worker inputs. Public/reference choices freeze before generations.

Primary endpoint and contrasts remain ID-N, I-B, D-B, ID-I, ID-D and the
factorial interaction; report only complete numerical pairs. References include
template, unconditional map, source11-repeat rule, raw validation, matched
calibration hard choice and matched convex blend. Bootstrap seed611101 is
conditional on these tasks and fits, not independent-agent inference.

This is the first scientific stream-enabled cohort, with new subjects. It can
test whether the earlier delivery stop was transport-specific, and whether the
operational prior factorial affects an actual endpoint. It cannot identify a
universal prior law, model-version effect, autonomous EGAB gain or top-tier
readiness. Do not append subjects or favorable blocks after observing outcomes.

Runner: `paper/analysis/run_prior_eeg_stream_transfer.py`.
Artifacts: `paper/analysis/results/prior_eeg_stream_transfer_raw/`.
