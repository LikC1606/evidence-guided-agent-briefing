# Pagination receipts on four additional small models

Verified 10,272 native grades across 12 complete model and split pairs.
The data and native evaluator are AppWorld 0.1.0 and 0.1.3.post1.
Dev, Test Normal, and Test Challenge contain 57, 168, and 417 tasks.
The three review arms use the same first checkpoint, initial state and instruction.
The full receipt adds unchecked successor indices to scope history.

Of the eight held-out comparisons with the pagination instruction, only
Gemma 4 E4B on Challenge has a 95% scenario interval above zero. The
receipt completes 37 tasks against 28 with instruction and 31 with
scope history. All eight intervals against scope history include zero.
API attempts increase against instruction in all eight comparisons.

On Dev, the Ministral receipt raises the number of episodes that read a
listed successor before acting from 10 with history to 24. It passes
13 tasks against 16 with history, with three paired wins and six losses.

Each checkpoint uses one inference seed. Gemma changes its serving
memory fraction between the Normal reference and continuations.
Ministral uses eight runner workers on Normal and two replicas with up
to 16 workers each for the Challenge continuations. The Challenge
replica audit preserves all 417 Guided ReAct grades and records the
209/208 assignment, with all three review arms for a task on one replica.
[Execution protocol](../../research/appworld-additional-checkpoints.md) ·
[Audited counts](appworld-additional-small-models-20261121.json) ·
[Previous small Qwen comparison](appworld-small-qwen-20261120.md)

Each cell lists the number of native task completions and scenario completions.

| Model | Split | Reviewed | Guided ReAct | Instruction | Scope history | Full receipt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | Dev | 21/57 | 4 / 0 | 5 / 0 | 5 / 0 | 4 / 0 |
| Qwen2.5-7B-Instruct | Normal | 66/168 | 5 / 0 | 5 / 0 | 6 / 0 | 7 / 0 |
| Qwen2.5-7B-Instruct | Challenge | 222/417 | 6 / 0 | 9 / 0 | 11 / 0 | 10 / 1 |
| Qwen3-4B-Instruct-2507 | Dev | 35/57 | 10 / 2 | 10 / 2 | 13 / 2 | 14 / 3 |
| Qwen3-4B-Instruct-2507 | Normal | 117/168 | 26 / 2 | 24 / 2 | 26 / 1 | 30 / 2 |
| Qwen3-4B-Instruct-2507 | Challenge | 275/417 | 32 / 1 | 28 / 1 | 31 / 2 | 30 / 1 |
| Gemma 4 E4B IT | Dev | 29/57 | 14 / 2 | 12 / 2 | 12 / 2 | 15 / 3 |
| Gemma 4 E4B IT | Normal | 105/168 | 41 / 5 | 37 / 4 | 35 / 5 | 35 / 4 |
| Gemma 4 E4B IT | Challenge | 248/417 | 38 / 3 | 28 / 2 | 31 / 2 | 37 / 2 |
| Ministral 3 8B Instruct BF16 | Dev | 43/57 | 9 / 2 | 11 / 2 | 16 / 3 | 13 / 2 |
| Ministral 3 8B Instruct BF16 | Normal | 126/168 | 33 / 2 | 33 / 3 | 36 / 4 | 36 / 3 |
| Ministral 3 8B Instruct BF16 | Challenge | 281/417 | 42 / 2 | 35 / 3 | 40 / 2 | 42 / 3 |

Cross-application completion uses the tasks labeled with two or more apps in the native metadata.
Each cell lists task and scenario completions.

| Model | Split | Tasks / scenarios | Guided ReAct | Instruction | Scope history | Full receipt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | Dev | 21 / 7 | 0 / 0 | 1 / 0 | 0 / 0 | 0 / 0 |
| Qwen2.5-7B-Instruct | Normal | 90 / 30 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 |
| Qwen2.5-7B-Instruct | Challenge | 261 / 87 | 0 / 0 | 2 / 0 | 1 / 0 | 0 / 0 |
| Qwen3-4B-Instruct-2507 | Dev | 21 / 7 | 0 / 0 | 0 / 0 | 0 / 0 | 1 / 0 |
| Qwen3-4B-Instruct-2507 | Normal | 90 / 30 | 4 / 0 | 3 / 0 | 3 / 0 | 4 / 0 |
| Qwen3-4B-Instruct-2507 | Challenge | 261 / 87 | 9 / 0 | 7 / 0 | 7 / 1 | 7 / 0 |
| Gemma 4 E4B IT | Dev | 21 / 7 | 2 / 0 | 1 / 0 | 1 / 0 | 2 / 0 |
| Gemma 4 E4B IT | Normal | 90 / 30 | 9 / 0 | 6 / 0 | 3 / 0 | 3 / 0 |
| Gemma 4 E4B IT | Challenge | 261 / 87 | 14 / 1 | 7 / 0 | 9 / 0 | 8 / 0 |
| Ministral 3 8B Instruct BF16 | Dev | 21 / 7 | 1 / 0 | 1 / 0 | 1 / 0 | 1 / 0 |
| Ministral 3 8B Instruct BF16 | Normal | 90 / 30 | 7 / 0 | 4 / 0 | 4 / 0 | 6 / 0 |
| Ministral 3 8B Instruct BF16 | Challenge | 261 / 87 | 19 / 0 | 10 / 1 | 11 / 0 | 12 / 0 |

Held-out task gains use the full split denominator. Intervals use the archived scenario bootstrap.

| Model | Split | Full receipt vs instruction, pp [95% CI] | Wins / losses | Full receipt vs scope history, pp [95% CI] | Wins / losses |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | Normal | +1.19 [0.00, 2.98] | 2 / 0 | +0.60 [0.00, 1.79] | 1 / 0 |
| Qwen2.5-7B-Instruct | Challenge | +0.24 [-0.72, 1.20] | 3 / 2 | -0.24 [-1.20, 0.48] | 1 / 2 |
| Qwen3-4B-Instruct-2507 | Normal | +3.57 [-0.60, 8.93] | 9 / 3 | +2.38 [-1.19, 7.14] | 6 / 2 |
| Qwen3-4B-Instruct-2507 | Challenge | +0.48 [-0.48, 1.44] | 4 / 2 | -0.24 [-1.20, 0.72] | 2 / 3 |
| Gemma 4 E4B IT | Normal | -1.19 [-4.76, 1.79] | 3 / 5 | +0.00 [-2.38, 2.38] | 2 / 2 |
| Gemma 4 E4B IT | Challenge | +2.16 [0.24, 4.08] | 11 / 2 | +1.44 [-0.24, 3.36] | 8 / 2 |
| Ministral 3 8B Instruct BF16 | Normal | +1.79 [-1.79, 5.36] | 7 / 4 | +0.00 [-4.76, 4.17] | 8 / 8 |
| Ministral 3 8B Instruct BF16 | Challenge | +1.68 [-0.48, 4.08] | 16 / 9 | +0.48 [-1.68, 2.64] | 12 / 10 |

Costs compare the pagination instruction and full receipt arms. Both include their shared prefix.

| Model | Split | Model calls | Input tokens | Output tokens | API attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | Dev | 1,099 → 1,126 | 10,229,952 → 10,544,921 | 340,586 → 362,263 | 2,831 → 3,917 |
| Qwen2.5-7B-Instruct | Normal | 3,517 → 3,504 | 32,001,098 → 31,977,285 | 991,180 → 1,008,755 | 7,078 → 7,930 |
| Qwen2.5-7B-Instruct | Challenge | 9,788 → 9,690 | 93,166,744 → 92,494,810 | 2,740,563 → 2,802,749 | 15,923 → 22,477 |
| Qwen3-4B-Instruct-2507 | Dev | 604 → 648 | 4,556,478 → 5,052,733 | 80,565 → 90,374 | 1,265 → 2,224 |
| Qwen3-4B-Instruct-2507 | Normal | 2,255 → 2,331 | 17,855,086 → 18,688,776 | 265,428 → 280,157 | 2,866 → 3,337 |
| Qwen3-4B-Instruct-2507 | Challenge | 6,022 → 6,127 | 52,100,942 → 53,674,249 | 769,904 → 802,533 | 5,913 → 6,451 |
| Gemma 4 E4B IT | Dev | 632 → 684 | 5,801,470 → 6,583,991 | 125,929 → 138,019 | 1,345 → 1,526 |
| Gemma 4 E4B IT | Normal | 2,493 → 2,503 | 25,971,383 → 26,375,902 | 460,962 → 488,559 | 3,696 → 4,658 |
| Gemma 4 E4B IT | Challenge | 6,182 → 6,430 | 68,497,193 → 72,161,309 | 1,000,453 → 1,032,630 | 6,195 → 6,884 |
| Ministral 3 8B Instruct BF16 | Dev | 1,086 → 1,097 | 9,341,450 → 9,481,091 | 134,829 → 142,777 | 1,849 → 3,502 |
| Ministral 3 8B Instruct BF16 | Normal | 3,330 → 3,463 | 30,017,570 → 31,919,174 | 481,608 → 516,642 | 4,591 → 5,474 |
| Ministral 3 8B Instruct BF16 | Challenge | 10,006 → 10,097 | 100,852,148 → 103,426,441 | 1,536,896 → 1,606,041 | 11,294 → 14,642 |

The Dev counts below show how many agents read a listed successor before the next write or submission.

| Model | Matched first reviews | Instruction | Scope history | Full receipt |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | 21 | 2 | 5 | 5 |
| Qwen3-4B-Instruct-2507 | 35 | 0 | 6 | 15 |
| Gemma 4 E4B IT | 29 | 0 | 0 | 9 |
| Ministral 3 8B Instruct BF16 | 43 | 2 | 10 | 24 |

These Guided ReAct diagnostics use only Dev. Each count is out of 57 tasks.

| Model | Reached 30 turns without submitting | Repeated a code cell and its error at least 15 times |
| --- | ---: | ---: |
| Qwen2.5-7B-Instruct | 25 | 17 |
| Qwen3-4B-Instruct-2507 | 0 | 0 |
| Gemma 4 E4B IT | 0 | 0 |
| Ministral 3 8B Instruct BF16 | 6 | 0 |
