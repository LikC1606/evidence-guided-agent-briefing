# Stage-5 service correction before any observed model output

The first locally frozen batch, `paper/analysis/results/stage5_raw/`, used the
legacy client's default host and fallback credential. All 80 requests returned
HTTP 401; none returned a generation or an observed correctness outcome.
The complete failed batch and its manifest are retained unchanged. These are
80 transport-unknown cells, not 80 incorrect solutions.

Read the existing `westlakeHPC` provider's `base_url` and named credential
environment variable from the local configuration. An authenticated `/models`
request returned HTTP 200 and listed both `deepseek` and `glm-flash`. The failed
legacy default points to a different host from the configured provider.

Execute a new batch in `paper/analysis/results/stage5_configured_raw/` with that
provider. Freeze the same protocol, code, task sample, exact prompts and cell
ordering; the manifest's output directory and timestamp necessarily change.
Before requests, save a service provenance sidecar containing the provider name,
base URL, credential variable name (never its value), authentication check status,
failed-batch manifest and raw hashes, new manifest hash, and this amendment hash.
No treatment, parser, model alias, temperature, budget, cohort or analysis change
is made. There were no model outcomes on which to select a rerun. The new batch
is reported separately from the all-401 batch; all subsequent service failures
remain unknown without outcome-dependent regeneration.
