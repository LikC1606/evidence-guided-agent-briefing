# Numerical delivery checks: task contract repaired

2026-10-06. Four interface-development requests, zero scientific calls. These
records neither repair the closed EEG campaign nor estimate general reliability.

The first two fixed requests, one per alias, both return complete centered-ridge
programs but import `os` to set numerical threading. The prompt requested one
thread without listing the import whitelist; both fail the static gate before
their mathematics is evaluated. This is an avoidable specification omission,
not evidence of failed scientific reasoning. Both primary failures are retained.

A separate two-request protocol appends the same explicit allowed-import list,
forbids `os` and environment modification, and explains that the runner controls
threads. Both aliases then return stop-terminated code and pass both synthetic
numerical cases, including the constant-source case. No prior program is edited,
and there is no retry, expansion or further calibration request in this round.

| Check | Alias | Completion tokens | Reasoning tokens | Gate |
| --- | --- | ---: | ---: | --- |
| Original neutral task | deepseek-flash | 1770 | 1519 | Unsupported import |
| Original neutral task | glm-flash | 1290 | 908 | Unsupported import |
| Explicit import contract | deepseek-flash | 1990 | 1799 | Pass both cases |
| Explicit import contract | glm-flash | 3877 | 3670 | Pass both cases |

Both settings use max_tokens32768, .6 temperature, normal mode, one attempt and
480-second timeout at http://47.114.62.223/v1. No zero-reasoning gate is used.
Following the rule fixed before the second checks, the selected alias is
deepseek-flash. A trivial/specified ridge implementation cannot guarantee
delivery on free scientific programming. Prompt/budget/model causality is not
identified, and aliases are not immutable versions.

Protocols: `docs/prior-numerical-delivery-calibration-protocol.md` and
`docs/prior-numerical-delivery-contract-protocol.md`.
Raw records: `paper/analysis/results/prior_numerical_delivery_calibration_raw/`
and `paper/analysis/results/prior_numerical_delivery_contract_raw/`.
Each contains frozen payloads, separate starts, full replies/code, execution
results and terminal analysis hashes. The next scientific cohort has its own
protocol, data and failure accounting.
