# Pagination receipts with four smaller Qwen checkpoints

The audits verify 10,272 native grades across 12 model and split pairs.
AppWorld's official Dev, Test Normal and Test Challenge splits contain
57, 168 and 417 tasks. Each checkpoint generates its own Guided ReAct
reference. The three review arms share the first checkpoint, the initial
state and the pagination instruction. Scope history adds observed query
scopes and positions. The full receipt also lists unchecked successors.

Each result cell gives native task, scenario and cross-app task
completions, in that order. The scenario denominators are 19, 56 and 139,
and the cross-app task denominators are 21, 90 and 261.

| Checkpoint | Split | Reviewed | Guided | Instruction | Scope history | Full receipt |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | Dev | 1/57 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Qwen3.5-2B | Normal | 2/168 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Qwen3.5-2B | Challenge | 14/417 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Qwen3.5-4B | Dev | 37/57 | 11 / 1 / 2 | 15 / 3 / 2 | 18 / 3 / 3 | 22 / 5 / 4 |
| Qwen3.5-4B | Normal | 116/168 | 46 / 5 / 16 | 45 / 6 / 14 | 46 / 5 / 11 | 60 / 11 / 15 |
| Qwen3.5-4B | Challenge | 281/417 | 64 / 6 / 32 | 63 / 6 / 27 | 71 / 6 / 28 | 80 / 8 / 36 |
| Qwen3-8B | Dev | 24/57 | 10 / 1 / 0 | 10 / 1 / 0 | 10 / 1 / 0 | 10 / 1 / 0 |
| Qwen3-8B | Normal | 88/168 | 26 / 3 / 3 | 26 / 3 / 2 | 26 / 3 / 3 | 26 / 3 / 3 |
| Qwen3-8B | Challenge | 189/417 | 22 / 2 / 5 | 20 / 2 / 6 | 20 / 2 / 5 | 24 / 2 / 6 |
| Qwen3.5-9B | Dev | 23/57 | 19 / 3 / 3 | 20 / 3 / 4 | 20 / 4 / 3 | 26 / 5 / 5 |
| Qwen3.5-9B | Normal | 98/168 | 73 / 11 / 29 | 72 / 12 / 27 | 73 / 11 / 29 | 82 / 13 / 33 |
| Qwen3.5-9B | Challenge | 289/417 | 128 / 22 / 68 | 123 / 21 / 62 | 128 / 21 / 66 | 130 / 21 / 63 |

Pairs use the scenario bootstrap from the native audit.
Both differences use the full official split as denominator.

| Checkpoint | Split | Full receipt vs instruction, pp [95% CI] | Wins / losses | Full receipt vs scope history, pp [95% CI] | Wins / losses |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | Dev | +0.00 [0.00, 0.00] | 0 / 0 | +0.00 [0.00, 0.00] | 0 / 0 |
| Qwen3.5-2B | Normal | +0.00 [0.00, 0.00] | 0 / 0 | +0.00 [0.00, 0.00] | 0 / 0 |
| Qwen3.5-2B | Challenge | +0.00 [0.00, 0.00] | 0 / 0 | +0.00 [0.00, 0.00] | 0 / 0 |
| Qwen3.5-4B | Dev | +12.28 [-1.75, 28.07] | 9 / 2 | +7.02 [-5.26, 17.54] | 6 / 2 |
| Qwen3.5-4B | Normal | +8.93 [3.57, 14.88] | 17 / 2 | +8.33 [4.17, 13.10] | 16 / 2 |
| Qwen3.5-4B | Challenge | +4.08 [1.20, 7.43] | 25 / 8 | +2.16 [-0.48, 5.04] | 20 / 11 |
| Qwen3-8B | Dev | +0.00 [0.00, 0.00] | 0 / 0 | +0.00 [0.00, 0.00] | 0 / 0 |
| Qwen3-8B | Normal | +0.00 [-1.79, 1.79] | 1 / 1 | +0.00 [-1.79, 1.79] | 1 / 1 |
| Qwen3-8B | Challenge | +0.96 [0.00, 2.16] | 5 / 1 | +0.96 [0.24, 1.92] | 4 / 0 |
| Qwen3.5-9B | Dev | +10.53 [1.75, 21.05] | 6 / 0 | +10.53 [1.75, 21.05] | 6 / 0 |
| Qwen3.5-9B | Normal | +5.95 [1.79, 10.71] | 12 / 2 | +5.36 [1.19, 9.52] | 11 / 2 |
| Qwen3.5-9B | Challenge | +1.68 [-1.20, 4.56] | 22 / 15 | +0.48 [-1.92, 3.12] | 15 / 13 |

Costs compare instruction with the full receipt and include the shared prefix.

| Checkpoint | Split | Model calls | Input tokens | Output tokens | API attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | Dev | 1,710 → 1,693 | 16,170,980 → 15,997,286 | 264,144 → 261,348 | 950 → 968 |
| Qwen3.5-2B | Normal | 4,933 → 4,934 | 44,950,895 → 44,915,055 | 751,146 → 747,245 | 2,585 → 2,586 |
| Qwen3.5-2B | Challenge | 12,354 → 12,356 | 117,687,356 → 117,926,352 | 1,782,771 → 1,818,502 | 9,583 → 9,560 |
| Qwen3.5-4B | Dev | 895 → 871 | 8,567,542 → 8,261,291 | 166,034 → 171,257 | 1,778 → 2,490 |
| Qwen3.5-4B | Normal | 2,913 → 2,972 | 28,849,940 → 29,808,151 | 548,309 → 567,034 | 4,550 → 5,996 |
| Qwen3.5-4B | Challenge | 8,700 → 8,785 | 93,402,511 → 95,689,724 | 1,487,325 → 1,468,586 | 10,953 → 13,289 |
| Qwen3-8B | Dev | 1,110 → 1,114 | 9,739,158 → 9,855,560 | 116,413 → 130,260 | 4,657 → 4,890 |
| Qwen3-8B | Normal | 3,792 → 3,813 | 33,715,734 → 34,031,077 | 401,423 → 425,405 | 4,688 → 4,617 |
| Qwen3-8B | Challenge | 10,874 → 10,917 | 104,885,779 → 106,259,554 | 1,208,278 → 1,234,620 | 11,180 → 11,690 |
| Qwen3.5-9B | Dev | 916 → 948 | 8,094,070 → 8,545,111 | 143,209 → 148,023 | 2,113 → 3,266 |
| Qwen3.5-9B | Normal | 2,983 → 3,061 | 27,339,494 → 28,843,418 | 365,989 → 387,681 | 4,224 → 5,307 |
| Qwen3.5-9B | Challenge | 9,134 → 9,295 | 95,055,515 → 98,257,261 | 1,131,972 → 1,190,286 | 11,516 → 14,396 |

On Dev, count tasks that read at least one exact listed successor before the next write or submission.

| Checkpoint | First checkpoints | Instruction | Scope history | Full receipt |
| --- | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | 1 | 0 | 1 | 1 |
| Qwen3.5-4B | 37 | 4 | 6 | 13 |
| Qwen3-8B | 24 | 0 | 2 | 5 |
| Qwen3.5-9B | 23 | 1 | 1 | 5 |

The 2B Guided ReAct run reached the 30-turn cap before submission in 56/57 Dev tasks.
In 40 tasks, an identical nonempty Python cell and its final error line repeated at least 15 times. The native APIs
returned 396 successful responses across Dev.
These diagnostics describe the released checkpoint in the recorded
Guided ReAct harness and decoding setup.
