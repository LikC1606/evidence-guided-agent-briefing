# S30 - letting the model think is the first non-verifier lever that moves the score

Held-out 12 SciCode test problems / 85 sub-steps, arm `egab_v3` (routed units brief + incumbent
diagnostic repair loop), R=3. The only change is the chat-template flag the driver has passed as
`enable_thinking=False` since the first EGAB run: `EGAB_THINK=1` flips it for every call. Four
same-session arms; `s29/v3` is the identical arm recorded in the previous session as a drift check.

| arm | model | think | steps | acc |
|---|---|---:|---:|---:|
| `s29/v3` (previous session) | glm-flash | 0 | 49/85 | 57.6% |
| `ctrl` | glm-flash | 0 | 49/85 | 57.6% |
| `think_glm` (11/12 problems) | glm-flash | 1 | 51/76 | 67.1% |
| `think_deepseek` | deepseek | 1 | **59/85** | **69.4%** |
| `think_qwen` | Qwen | 1 | - | abandoned, see below |

**Findings**

- `think_deepseek` is **+10 sub-steps** over the control on the identical 12 problems
  (McNemar 1/11 discordant, **p=0.0063**; and +10, 10/0, **p=0.0020** against `s29/v3`). It is the
  largest single-run EGAB result recorded on this dataset - every non-ensemble arm before it sits
  in the 43-56/85 band, and 59/85 beats the best *fixed* config in any `egab_ptsel` pool
  (50-54/85).
- The gain is concentrated where the capability failures are: `p11` 9->12/12, `p63` 2->4/6,
  `p65` 5->6/6, `p64` 4->5/6, and **`p73` 0/9 -> 4/9** (a new record for the problem the audit
  called the least reachable). `p69` stays 1/8 and `p71` stays 9/9.
- **Thinking does not reach the 15 never-passed sub-steps.** `57.5 60.4 66.1 66.6 68.3 68.5 68.8
  69.2 69.3 69.5 69.7 73.6 73.7 73.8 73.9` are still unpassed by every arm. `p73`'s four new
  steps are `73.1-73.5`; the `73.6-73.9` tail (the private dict-key and ordering conventions) is
  untouched.
- The effect is model-specific, not "thinking is good": `think_glm` is 51/76 on 11 problems and
  paired against the control at 5/7 discordant, **p=0.77** - no effect, in the same 49-51 band as
  every other glm-flash `egab_v3` sample. Only `deepseek` converts the extra deliberation budget
  into passes.
- Session drift is zero: `ctrl` and `s29/v3` are both exactly 49/85. (Their per-sub-step vectors
  still differ in 6 places, i.e. the totals are reproducible and the individual steps are not.)
- `think_qwen` produced nothing in 32 min (0/12 problems) and was killed; its first problem had
  already burned 32 min of the pool with no completion. Qwen's thinking generation is not usable
  at this timeout, whatever the trivial-prompt probe suggested.

Reproduce:

```bash
EGAB_THINK=1 EGAB_LLM_SLOTS=8 python scripts/run_scicode_egab.py --arm egab_v3 --split test \
  --ids 11,58,57,63,60,64,65,66,68,71,69,73 --rounds 3 --model deepseek --jobs 8 \
  --outdir plan/egab-crossmodel-20261007/s30/think_deepseek
python scripts/analyze_scicode_s30.py
```

Runner: `run_s30.sh` (four arms in parallel). `EGAB_THINK` is read by `_think_extra()` in
`scripts/run_scicode_egab.py`; default 0 keeps every earlier arm byte-identical.

Follow-up S31 asks whether the verifier-selected ensemble still adds on top of the stronger
(thinking) draws: pool of 2x `egab_v3`/deepseek + 2x `egab_v3`/glm-flash, all with
`EGAB_THINK=1` (`--arm egab_ptsel_t`, `PTSEL_T_POOL`).
