# Failure-repair mismatch probe: completed accounting and decision

The remaining 25 frozen cells ran after the configured 47.114.62.223 endpoint
recovered. All 36 planned cells now have records: 25 model responses, ten
earlier HTTP 502/503 failures, and one earlier interrupted response-unknown
request. Consumed cells were never requested again. There are no unissued cells.

## Results

| Arm | Strict task correct / 12 planned | Provider-censored | Response-format failures | Matched numerical recovery after extraction | Validity retained after extraction | Valid-state AST preserved after extraction |
|---|---:|---:|---:|---:|---:|---:|
| N | 7/12 | 2 | 3 | 5/5 responses | 5/5 responses | 3/5 responses |
| RAW | 9/12 | 3 | 0 | 4/4 responses | 5/5 responses | 1/5 responses |
| COMPILED | 4/12 | 6 | 2 | 2/2 responses | 4/4 responses | 4/4 responses |

Strict scores are the frozen primary results and retain the planned denominator.
All five response-format failures are GLM replies containing a complete Python
fence plus surrounding explanation. None is length-terminated. A separate
post-hoc extraction replay executed exactly those blocks without editing code;
all five passed the original local verifier. Consequently, all 25 returned
programs were numerically correct after extraction. This does not turn the
eleven provider losses into successes or change primary scores.

The paired comparison is similarly limited. There is only one RAW/COMPILED
matched pair with both responses: both are correct. Three valid-state pairs
have both responses: after extraction both arms are correct in 3/3, neither
has a harmful edit, and AST preservation is RAW 1/3 versus COMPILED 3/3.
The additional RAW edits in these two pairs did not break local numerical
acceptance. AST preservation is not an equivalent endpoint to task utility.

The primary mismatch AST counts (RAW 1/6, COMPILED 2/6) mechanically satisfy
the frozen continuation rule. Its output remains eligible_for_followup_only.
It supplies no functional advantage: after extraction N already repairs every
observed failing starter, RAW retains validity for every observed valid starter,
and COMPILED has no observed harmful-edit reduction. Strict COMPILED also has
two formatting failures versus RAW's zero, distinct from its greater service
losses. Do not present either the raw ranking or selected response rates as a
causal content effect.

## Research decision

Stop expanding these three simple micro-tasks. They do not demonstrate a live
information gap in the observed no-prior responses. Preserve the cohort as
evidence that instructed code preservation, numerical utility, delivery grammar,
and provider availability are different endpoints. Do not upgrade the paper's
claim to a compiler improvement based on its mechanical continuation flag.

For the paper, the most defensible positive example remains the local Stokes
runtime fact: an explicit MUMPS factor backend resolves a demonstrated solver
failure, while provenance checks expose apparently finite false recovery. The
existing action arm's 6/6 versus no-prior 0/6 is a fixed-budget single-task
observation with delivery confounding; it is not a general knowledge-transfer
result. Focus the short-paper contribution on observable failure evidence,
environment-bound repair, and independent acceptance, with the micro-task
probe as the boundary case.

Applicability gates here are supplied by the experimenter, RAW explicitly says
its material is mismatched, acceptance uses one fixture per task, and there is
one sample per cell. These limitations remain after parser replay.

## Reproduction

Original results: `artifacts/failure-repair-mismatch-probe-20261008-v3/analysis.json`.
Provider, paired, and post-hoc extraction analysis: `provider_accounting.json`
in the same directory. `campaign_status.json` covers all 36 cells; the earlier
`interruption_audit.json` retains the outage history. No frozen inputs changed.

Use the admitted runtime to reconstruct only the analysis, making no API call:

```bash
EGAB_LLM_BASE_URL=http://47.114.62.223/v1 \
  ../.cache/egab-pde-runtime/env/bin/python \
  scripts/analyze_failure_repair_mismatch_accounting.py
```

The analysis reads all request records and replays only the five saved
single-code-block format failures. It leaves primary responses and scores intact.
