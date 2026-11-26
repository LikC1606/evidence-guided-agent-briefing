# Feedback from an explicit unsuccessful tool outcome

Some tools return a normal response when the operation fails. The
adviser cites the response field if the public tool contract defines
its value as an unsuccessful outcome. For example, it can point to a
declared boolean acceptance flag that returned false. The host keeps
the original response and the actor decides whether to inspect a
prerequisite or continue.

We scanned all 800 original BFCL Multi-Turn episodes in each of two
existing EGAB archives. The adapter identified a single-call receipt
with one boolean explicitly described as indicating operation success
or failure, and continued at the first such false value. A separate
adapter for Python applied the same idea when a script produced stdout
and then exited with a nonzero status. Both used the archived controls,
original tasks, original graders, and Qwen2.5-7B-Instruct on physical
GPU 0.

| Archive and metric | Matched continuations | Native passes including untouched tasks | Wins / losses |
| --- | ---: | ---: | ---: |
| BFCL Multi-Turn, with precise argument feedback | 30/800 | 177 → 180 | 3 / 0 |
| BFCL Multi-Turn, earlier adviser configuration | 30/800 | 163 → 165 | 2 / 0 |
| SciBench quantitative, later configuration | 6/578 | 178 → 179 | 1 / 0 |
| SciBench quantitative, earlier configuration | 6/578 | 174 → 174 | 0 / 0 |
| BixBench, existing Python objective subset | 2/101 | 6 → 6 | 0 / 0 |

The BFCL comparisons share 20 triggered episode IDs and one winning
episode ID. In the later configuration, 27 of 30 checkpoints came
from the same verification operation, compared with 24 in the earlier
configuration. All whole-task gains came from that operation. The
exact paired p-values were 0.25 and 0.50. Same-turn success on the
cited operation was 3 → 3 and 0 → 1, respectively. This local metric
can count a retry with a different target. Native scoring independently
regraded all 120 BFCL outcomes from the 60 matched comparisons.

SciBench explicit correct final answers went from 176 to 177 and
173 to 173 across the two archives of the same questions. In BixBench
the same evidence yielded no whole-task change. The next call produced
new successful stdout in zero of the two advised episodes, compared
with both controls. The script exit variant stays in the archive.

The standalone runtime uses the boolean outcome rule when a tool
declares `success_field`. BFCL exposes it as `--cite-explicit-outcome`.
The normal BFCL entry point reproduced the cited note and native
receipt prefix at every matched checkpoint from the later archive.
The comparison normalized one pre-existing change to the wording of
identical-read feedback in the current runner. It required no model
calls.

In a standalone smoke test, the first tool call was fixed at a rejected
request. Qwen2.5-7B-Instruct received the note and native rejection
reason, changed the folder in its next request, and returned the
accepted receipt ID. This demonstrates the SDK path with a declared
custom tool. Standalone trace (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-smoke-20261125.idLZL2fY/events.jsonl`)

Later BFCL scores (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-20261125.FDmdl00y/dispatch-bfcl/summary.json`)
· Earlier BFCL scores (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-20261125.FDmdl00y/round4/dispatch-bfcl/summary.json`)
· Runtime replay check (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-20261125.FDmdl00y/runtime-parity.json`)
· Later SciBench scores (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-20261125.FDmdl00y/scibench/summary.json`)
· Earlier SciBench scores (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-20261125.FDmdl00y/scibench-round4/summary.json`)
· BixBench scores (local archive: `/data/lzh/workspace/outputs/research/egab-native-outcome-20261125.FDmdl00y/bix-summary.json`)
