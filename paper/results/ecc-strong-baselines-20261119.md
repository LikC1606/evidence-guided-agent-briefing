# Strong baseline comparison from the same first proposals

The follow-up uses all 232 archived first proposals in the two controlled
Spider studies. These comprise 40 monetary questions and 18 category
questions, two live database versions, and two models. Both new policies
start at the execution guard's first submitted scalar and its receipts.
The study uses the original SQLite snapshots and charges the full shared
prefix to each policy. The independent review prompt was fixed before
scoring. The deterministic rules were written for the visible metadata
conventions after the original feedback results were available.

| Condition | Execution guard | Generic review | Targeted ECC | Independent probe | Metadata rewrite |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dollar to cent | 13/80 | 38/80 | 59/80 | 36/80 | **80/80** |
| Unit unchanged | 80/80 | 80/80 | 80/80 | 80/80 | 80/80 |
| Category codes remapped | 21/36 | 21/36 | 21/36 | 21/36 | **36/36** |
| Category codes unchanged | 35/36 | 35/36 | 35/36 | 35/36 | **36/36** |

Independent probe review asks the same model to assess its first answer
against the question and current database with the remaining budget.
Gemma-4-31B-it makes all 23 corrections after rescaling and reaches 33/40
against 32/40 with targeted feedback. Five corrected proposals never
reached ECC review. Qwen3-8B draws on its initial observations and executes
no additional SQL across the 40 scaled episodes. It stays at 3/40
against 27/40 with targeted feedback. Probe preserves all 36 answers
on the remapped condition, including the 15 wrong answers.

The metadata rewrite uses a paired amount column or the historical and
current category dictionaries. It fixes all 67 wrong scaled proposals,
all 15 wrong remapped proposals, and the incorrect document count with
original codes. Among the repairs in the changed conditions, 18 amounts
and 14 category counts never reached ECC review. Both new baselines
preserve the correctness of every correct first proposal. They submit a
scalar on all 232 episodes.

| Condition | Additional probe SQL | Additional probe calls | Additional probe tokens | Additional rewrite SQL |
| --- | ---: | ---: | ---: | ---: |
| Dollar to cent | 62 | 146 | 263,846 | 134 |
| Unit unchanged | 51 | 131 | 198,776 | 73 |
| Category codes remapped | 15 | 51 | 79,737 | 42 |
| Category codes unchanged | 28 | 67 | 105,225 | 34 |

The rewrite adds zero model calls. SQL counts executed statements beyond
the guard prefix and excludes cache hits. The scaled probe and targeted
policies use 162 and 193 total SQL executions and 513,414 and 515,300
total tokens. On that condition, probe versus targeted has 5 wins and
28 losses with an exact database sign-flip \(p=0.05859375\). The rewrite
versus targeted has 21 wins and no losses (\(p=0.0625\)) after scaling and
15 wins and no losses (\(p=0.03125\)) after remapping. These tests describe
the paired outcomes on the selected databases. Direct repair depends on
the available representations and supported SQL forms.

## Recompute

From the repository root, use the compact paired [inputs](ecc-strong-baselines-20261119-inputs.json)
and [summary](ecc-strong-baselines-20261119.json).

```sh
/usr/bin/python3 paper/analysis/ecc_strong_baselines_results.py \
  --inputs paper/results/ecc-strong-baselines-20261119-inputs.json \
  --check paper/results/ecc-strong-baselines-20261119.json
```

The full archive is in
`/data/lzh/workspace/outputs/research/egab-acl-strong-baselines-20261118`.
The probe directory contains the frozen prompt, history hashes, and 232
new continuation receipts. The metadata directory contains the frozen rule
implementation and its per-proposal predictions, SQL receipts, and graded
outcomes. To regrade the archive with SQLite 3.45.1, run the following.

```sh
study_output=/data/lzh/workspace/outputs/research/egab-acl-strong-baselines-20261118
/usr/bin/python3 paper/analysis/ecc_strong_baselines_results.py \
  --probe "$study_output/probe" --metadata "$study_output/metadata" \
  --check paper/results/ecc-strong-baselines-20261119.json
```

The scorer verifies the shared histories, replays new query receipts from
the recorded model responses without calling the models, and checks the
policy budgets and paired grades. The metadata predictions also reproduced
byte for byte with the scoring labels and migration diagnostics removed.
See the [protocol](../ecc-strong-baselines-protocol.md) and the
[ACL manuscript](../acl-feedback/main.tex).
