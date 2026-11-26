# Reading the same file after a confirmed move

BFCL's filesystem read tools take names in the current directory. A
successful move can report both a folder and file name. After a read
fails on the old name or on the combined path, the adviser can cite that
receipt and state the local file name for the same read. It uses the
native error and a move that matches the original request in the same
directory. Later calls that touch either location, and successful
directory changes, invalidate the relevant evidence. The actor chooses
whether to retry. The runner exposes this option as
`--cite-observed-move` and reports the number of delivered citations.

We scanned all 800 original BFCL Multi-Turn episodes in each of two
existing EGAB archives. The later configuration used precise argument
feedback. We continued at the first eligible receipt with Qwen2.5-7B-Instruct
on physical GPU 0 after verifying the original message and receipt
prefix. Only the generic recent-moves text at that decision was replaced.
A read counts as recovered when the same operation uses the cited
local file name, the same other arguments, and the observed directory
before the next user turn. Tool calls include the shared prefix.

| Archive | Matched continuations | Same-turn reads recovered | Tool calls in those episodes | Native passes across 800 tasks |
| --- | ---: | ---: | ---: | ---: |
| Later configuration | 10 | 5 → 7 | 241 → 198 | 177 → 177 |
| Earlier configuration | 10 | 9 → 9 | 206 → 183 | 163 → 163 |

The complete-suite scores combine the continued native grades with
the original grades for the other 790 tasks in each archive. There
were no paired changes in native task completion. The two comparisons
share seven episode IDs and use the same model and decoding seed.
The current runner reproduced the advice at all 20 checkpoints
without model calls after normalizing a pre-existing identical-read
message change. The effect measures recovery and tool use on a small
set of observed failures.

Adding a destination path after the existing advice gave no read or
completion gain when the failure used the old name. Including attempts
that used the destination path kept same-turn reads at 5 of 10 and
lost one native pass. In the losing continuation the actor repeatedly
tried the combined path as a local name and reached the step limit.
Removing the move history on failures without an exact old-name
match lost one pass across four continuations. The removed receipt
actually identified the path the actor had attempted. These variants
motivated citing the relevant receipt with the folder and local file
name in separate fields of the advisory text.

## AppWorld Dev

Two complete 57-task archives had zero examples of a confirmed move
followed by a rejected read at the old location. A separate candidate
cited the sole successful write in a cell that later failed on a
Python expression. All 57 original tasks were replayed and scored
natively. Two matched cells received the advice and 55 trajectories
were unchanged. One actor avoided reissuing the write in the first
next cell. Native task passes held at 5/57, API attempts increased
from 2,700 to 2,731, and model calls increased from 665 to 687.
This variant remains in the experiment archive.

The local archive under `/data/lzh/workspace/outputs/research/` is
`egab-moved-location-20261126.UIJRXLfl`. The BFCL trial script is
`scoped_citation.py`. See `citation-round5/summary.json`,
`citation-round4/summary.json`, and `runtime-parity.json` for
matched results and the entry point check. The AppWorld replay and
native score audit are in `appworld/appworld-evidence/` and
`appworld/audit.json`.
