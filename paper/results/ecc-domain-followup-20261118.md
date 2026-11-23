# Dictionary checks on official statistics

The three policies matched **11/24** reference answers on 12 new LOCuST
questions. The dictionary rules never triggered. A follow-up with Qwen
removed the initial instruction to abstain. All three policies still
scored **1/12**, with one wrong answer reaching review. On a development
replay of three earlier mistakes, targeted review corrected two and
withheld one. Generic review withheld all three.

## New questions and repeated ACS samples

The [frozen protocol](../ecc-domain-followup-protocol.md) provides tables and
code dictionaries without a migration notice. Qwen3-8B and Gemma-4-31B-it
share their first attempts across all policies. A deterministic check looks
for a `SUM` that can mix a total with its parts, or a zero count whose
positive literal filter uses a code absent from the dictionary. At the
budget limit the two review policies withhold a flagged answer.

| Cohort and model | Each policy correct | Wrong submissions | Actor abstentions | Reviewer triggers | SQL per policy |
| --- | ---: | ---: | ---: | ---: | ---: |
| LOCuST, both models | 11/24 | 4 | 9 | 0 | 77 |
| LOCuST, Qwen3-8B | 1/12 | 2 | 9 | 0 | 21 |
| LOCuST, Gemma-4-31B-it | 10/12 | 2 | 0 | 0 | 56 |
| ACS 2018, both models | 4/6 | 1 | 1 | 0 | 8 |
| ACS 2017, both models | 2/2 | 0 | 0 | 0 | 6 |

All 32 model and question runs completed with zero infrastructure errors.
Qwen abstained on nine new questions while there was unused query budget.
The rules interrupted zero correct answers and caught zero of four wrong
numeric or text submissions on LOCuST. They miss a proposed zero following a
`NULL` sum and an average made over the wrong categories. In one Gemma case
the question can be read as asking for two import quantities, but the
reference SQL combines two annual statistics into one average. In the
other, the ratio `0.29742218` fails the percentage reference `29.74`.
Accepting it as an equivalent fraction would raise all three scores to
12/24.

On the repeated Census samples, Qwen counts 115 Massachusetts records
using a code that remains populated in the 2018 release. The applicable
dictionary split the old group across two codes and the reference is 130.
The absence check cannot detect this failure. All three 2018 state
samples share this one real change. The new LOCuST questions use seven
SQLite databases and the released fact snapshot. Nine of 12 reference
answers can still be reproduced from current CBS fact data. Two current
answers are null, and one changes from 0.63 to 0.625. The test scores
against the benchmark version.

## Follow-up on the abstention instruction

We repeated all 12 Qwen questions after removing one sentence from the
initial prompt, the instruction to submit `ABSTAIN` if the evidence could
not settle the answer. The reviewer, budgets, questions, and databases
were fixed. The actor could still abstain, and both review messages still
offered that option.

| Policy | Correct | Wrong submissions | Withheld by reviewer | SQL |
| --- | ---: | ---: | ---: | ---: |
| Guard | 1/12 | 11 | 0 | 30 |
| Generic | 1/12 | 10 | 1 | 31 |
| Targeted | 1/12 | 11 | 0 | 32 |

Qwen made no voluntary abstentions in this follow-up. The checker
interrupted zero correct answers and flagged one of 11 wrong guard
answers. On LOCuST 234, targeted feedback replaces a sum across categories
with a filter for biogasoline. The date predicate still omits 2016.
The answer changes from 113,039 to 21,778 TJ against a reference of
26,827 TJ. The missing 2016 value is 5,049 TJ. The generic branch withholds
the proposal at the rejection limit. This prompt comparison uses one
model and one rollout per prompt and question.

## Development replay

The first domain pilot used the previous ECC rule. On eight LOCuST
questions its scores were 7/16, 8/16, and 8/16 for guard, generic, and
targeted. Four of nine wrong guard answers reached review. The three
policies scored 4/6 on the 2018 ACS samples. Two failures used the old SOC
code and returned zero.

We reconstructed the original query receipts and resumed each selected
Qwen answer with each review message. This keeps the task, proposal and
evidence the same at the review point. The original prompt included a
migration notice.

| Case | Guard | Generic | Targeted | Reference |
| --- | ---: | ---: | ---: | ---: |
| LOCuST 004, sum of total and components | 50,158 | Withheld | 25,079 | 25,079 |
| ACS 2018, Colorado, obsolete SOC filter | 0 | Withheld | 62 | 62 |
| ACS 2018, Massachusetts, obsolete SOC filter | 0 | Withheld | Withheld | 130 |

The targeted Colorado continuation finds the current occupation codes and
counts both. In Massachusetts it applies SOC codes to the occupation
field and the checker withholds the resulting zero. The controls retain
an actual zero for an in-dictionary code with no sample rows and allow
a correctly scoped sum of either the total alone or the listed parts.
The full trajectories use 5, 9, and 11 SQL statements for guard, generic,
and targeted respectively. These three trajectories were used to design
the checks. The replay demonstrates the behavior on those examples.

## Reproduction

The run archive is
`/data/lzh/workspace/outputs/research/egab-acl-domain-followup-20261118`.
It holds the input preparation script, two smoke runs, frozen dictionaries
and databases, independent scoring references, raw triplets, rule replay
and continuation receipts. The main freeze SHA256 is
`719a2d8cd2248d9ff02f0db8f50cdea2e24b03e0be7fe47dce927b9d8f5e51d4`.
The prompt control freeze SHA256 is
`6d4b09d26e6ac162a482a21a18a1b6ed892170b0c93ebb6640c8f27f72dece33`.

```bash
run=/data/lzh/workspace/outputs/research/egab-acl-domain-followup-20261118
PYTHONPATH="$run/.deps" /usr/bin/python3 paper/analysis/ecc_domain_followup_results.py \
  "$run" --check "$run/results.json"
PYTHONPATH="$run/.deps" /usr/bin/python3 paper/analysis/ecc_domain_followup_results.py \
  "$run/prompt-control" --check "$run/prompt-control/results.json"
```

The scorer verifies the shared history, the first proposal and review
plan, and the SQL, call and token counters. The online reviewer makes no
SQL calls. The index uses 22 catalog and dictionary queries across the
11 scored SQLite databases. Shared setup includes 41 cached metadata
receipts, plus 29 archived CBS metadata responses. SQL reported above
excludes setup and smoke checks.

Sources include the [LOCuST v0.4 release](https://raw.githubusercontent.com/lagewel001/LOCuST/85ca939f3eaf78b19f46717af367a8051ce2c706/README.md),
[CBS biofuel table](https://www.cbs.nl/en-gb/figures/detail/84714ENG),
and [U.S. Census occupation classification](https://www.census.gov/topics/employment/industry-occupation/about/occupation.html).
