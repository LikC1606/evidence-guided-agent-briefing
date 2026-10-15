# Vectorization Westlake execution protocol

This is a frozen provider-specific development and replication contract, not a
public preregistration or an independent scientific-task validation. Existing
Codex partial campaigns and the historical vectorization negative result are
preserved. No prior, task, correctness tolerance, public timing policy, or sealed
case is revised in response to either campaign's outcomes.

The first run is an infrastructure pilot: one repeat, four arms, three rounds,
twelve planned proposals. It checks provider output, isolated correctness and
timing feedback, adaptive state updates, and completion. It does not open the
sealed endpoint or estimate a treatment effect. A terminal provider failure
retains the partial record and is not resumed with a different model or budget.

If the pilot completes, a fresh root freezes a full 24-repeat permutation block
with the same four arms and three rounds (288 planned proposals). The requested
alias is `deepseek-flash` at `http://47.114.62.223/v1`, temperature 0.6, max
output 8192, timeout 180 seconds, one HTTP attempt per proposal attempt, and one
harness proposal attempt. No automatic output expansion or content retry is
allowed. Invalid JSON, length-terminated content, and invalid code consume a
candidate slot; the baseline incumbent remains available. Provider transport
failure is fail-stop under the existing harness contract, with no endpoint
estimate from incomplete arms. Record requested and returned model IDs, raw
response, usage, prompt and request hashes, and every public checker result.

The provider sees only the frozen JSON schema and the harness's current prompt,
including public history and the assigned material. It receives no file tools,
host data, verifier cases, or other arms' results. Candidate execution retains
the existing mount/network/PID namespaces, one CPU/thread, credential-free
environment, immutable-file checks, static source validation, and keep rule.

The primary endpoint contrast remains `ADAPTIVE_PRIOR - STATIC_CARDS` in
correctness-gated sealed runtime; secondary contrasts remain those in
`docs/vectorization-autoresearch-preregistration.md`. The endpoint analysis
contract must be frozen before proposals and opened only after a hash-audited
`search_complete.json`. The public pilot is not pooled with the full campaign.
Repeat labels pair artifacts; they do not control generation seeds and are not
independent task families. Any completed result is a same-task provider-specific
replication, not a substitute for multiple independent scientific endpoints.

The launcher `paper/analysis/run_vectorization_westlake.py` archives no API key.
Its provider metadata and source hash are included in the search-plan freeze.
The extra schema text is identical across arms, and local schema/source
validation remains authoritative. The gateway does not promise immutable model
versions or reasoning-effort control; the plan labels that setting `not_exposed`.
