# Coverage checks on official statistics

Targeted feedback corrected three naturally occurring errors on 12 new
LOCuST questions and six ACS PUMS questions. Across the two models, the
execution guard and generic review each matched **21/36** reference
scalars. Targeted review matched **24/36**. The checker flagged **3/15**
wrong guard submissions and **0/21** correct ones. [Frozen protocol](../ecc-domain-coverage-protocol.md)

The checker looks for a scalar fact receipt that supports the proposed
answer. It tries expanding a closed annual range or using the full set of
documented successors for an old occupation group. It leaves all other
filters and the aggregate fixed and compares the scalars on the same
snapshot. Both review groups start from the same proposal and see the same
trigger. The targeted message names the omitted codes. The initial actor
prompt follows the prior prompt control and omits the invitation to abstain.
Both review messages offer abstention.

| Cohort | Guard | Generic | Targeted | Wrong guard answers reviewed | Correct guard answers reviewed |
| --- | ---: | ---: | ---: | ---: | ---: |
| LOCuST, Qwen3-8B | 1/12 | 1/12 | 3/12 | 2/11 | 0/1 |
| LOCuST, Gemma-4-31B-it | 10/12 | 10/12 | 10/12 | 0/2 | 0/10 |
| ACS, Qwen3-8B | 4/6 | 4/6 | 5/6 | 1/2 | 0/4 |
| ACS, Gemma-4-31B-it | 6/6 | 6/6 | 6/6 | 0/0 | 0/6 |
| Total | 21/36 | 21/36 | 24/36 | 3/15 | 0/21 |

| Reviewed natural proposal | Guard | Generic | Targeted and reference |
| --- | ---: | --- | ---: |
| LOCuST 8, mean school spending for 1950–1952 | 64 | Withheld | 66.6667 |
| LOCuST 51, mean school spending for 1996–2000 | 5,978.75 | Withheld | 6,259.6 |
| ACS Massachusetts 2018, old occupation group 6765 | 6 | Withheld | 8 |

Both annual queries compared CBS period codes with a bare year upper
bound. The old occupation code still counts six people, and including code
6540 adds two. The generic continuations reach the rejection limit. There
are three withheld outcomes in that arm, zero in the other arms, and zero
voluntary abstentions across all arms. The other 12 wrong proposals pass
without review. They include category errors, `NULL` or prose in place of
a numeric answer, and a count that uses only the first row of a crosswalk
subquery. One Gemma answer appends `kton` to the reference numeric value and
fails the scalar scorer.

| Policy | Wrong submissions | Withheld | Actor SQL | Checker SQL | Actor calls | Actor tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Guard | 15 | 0 | 106 | 0 | 156 | 246,083 |
| Generic | 12 | 3 | 106 | 44 | 170 | 273,005 |
| Targeted | 12 | 0 | 110 | 24 | 166 | 271,319 |

Logical costs charge the shared prefix to each policy. With shared work
counted once, the rollout uses 110 actor SQL statements, 48 checker SQL
statements, 180 calls, and 298,241 actor tokens. The checker makes no LLM
calls. The figures exclude setup, smoke tests, and replays.

## Controlled omissions

In a separate offline check, removing the last year changes the scalar on
LOCuST 8, 20, 42, 51, 163, and 210. The checker flags all six. The scalar
stays zero on line 91 and the checker lets it pass. Both single-year cases,
both monthly cases, and the quarterly case pass with their intended scope.
The model runs use the original questions on the released fact snapshots.
[LOCuST v0.4](https://raw.githubusercontent.com/lagewel001/LOCuST/85ca939f3eaf78b19f46717af367a8051ce2c706/README.md) · [CBS period codes](https://www.cbs.nl/en-gb/our-services/open-data/statline-as-open-data/time-series)

| ACS group and sample | One code | Complete scope | Review |
| --- | ---: | ---: | --- |
| 7950, Minnesota 2018 | 34 | 50 | Triggered |
| 6765, Massachusetts 2018 | 6 | 8 | Triggered |
| 4520, Massachusetts 2018 | 59 | 88 | Triggered |
| 6440, Massachusetts 2018 | 2 | 166 | Triggered |
| 4610, Wyoming 2018, single successor | 25 | 25 | Pass |
| 7950, Massachusetts 2017, same version | 11 | 11 | Pass |

The ACS questions specify the old group. The crosswalk uses four group
splits, including two where the old code still occurs. The counts reproduce
independently from SOC membership on the original samples. Every complete
query passes the offline review. [Census TP78 and crosswalks](https://www.census.gov/data/tables/time-series/demo/industry-occupation/acs-tp78.html)

## Development replay

LOCuST 234 reuses the previous wrong receipt. The check identifies
`2016JJ00` and takes the scalar from 21,778 to 26,827 TJ. The older
Massachusetts count of 115 passes under the original group descriptions.
On a development copy with the 2017 group made explicit in the question
and its mapping exposed, the checker identifies the omitted code and
recomputes 130 on the unchanged sample rows.

The newly missed ACS 4520 proposal uses `OCCP = (SELECT new_code ...)`.
SQLite takes the first row of that scalar subquery. An added check compares
this count with membership in the full crosswalk result. Starting from the
archived proposal with the same remaining budget, targeted feedback elicits
the membership query and the actor submits 88. Generic review withholds
at the rejection limit. The one-case development replay uses a rule written
after observing the miss, outside the 36 primary rollouts.
[SQLite subquery expressions](https://www.sqlite.org/lang_expr.html#subquery_expressions)

## Reproduction

The run archive is
`/data/lzh/workspace/outputs/research/egab-acl-domain-coverage-20261118`.
It holds the data builders and source provenance, frozen snapshots, model
settings, two smoke tests, 36 shared rollouts, and the replay receipts.
The freeze SHA256 is
`f1f192922f7196c46fdd1ad1bd915ea83814775b841f8aa2973702d0bc8d50ea`.

```bash
run=/data/lzh/workspace/outputs/research/egab-acl-domain-coverage-20261118
PYTHONPATH="$run/.deps" /usr/bin/python3 "$run/ecc_domain_coverage_results.py" "$run" --check
PYTHONPATH="$run/.deps" /usr/bin/python3 "$run/ecc_occupation_subquery_replay.py" "$run"
```

The main scorer reproduces the recorded checker statements, verifies the
shared history and budget counters, and reproduces the omission probes.
The replay command regrades the saved continuation if present. The
selected questions and one rollout per model support a diagnostic
comparison. The study leaves the frequency of these failures on an
unselected workload and the effect across decoding runs unmeasured.
