# Evaluator-timeout replay (harness-defect audit)

SciCode's per-step evaluator (`scripts/scicode_eval.py:evaluate_step`, via
`evaluate_accumulated`) caps a sub-step at **180 s**. Four held-out sub-steps are
timeout-dominated: `57.5` (shooting method over `Emax/Estep`), `60.5` and `64.6`
(MC / GCMC sweeps over ~9 densities), and `66.6`. Across the three post-fix
held-out runs the timeouts are **uniform across arms**:

| arm | attempts | timeouts | steps with a timed-out incumbent |
|-----|---------:|---------:|---------------------------------:|
| base            | 547 | 21 (3.8%) | 7 |
| feedback_diag   | 533 | 18 (3.4%) | 7 |
| feedback_loc    | 424 | 12 (2.8%) | 4 |
| feedback_pos    | 534 | 20 (3.7%) | 7 |
| feedback_posloc | 539 | 18 (3.3%) | 7 |

So the 180 s cap is **not a confound for the arm contrast** — it hits base and the
repair arms identically.

## Does a bigger budget rescue the timed-out candidates?

`scripts/replay_scicode_timeouts.py` reconstructs the exact accumulated namespace
(`deps` + the incumbent code of every earlier sub-step, as `run_problem` built it)
and re-scores the recorded attempts with a larger timeout:

```
glm-flash base  p57.5: 2 timed-out attempt(s); recorded 0/3 -> 900s 0/3  timeout after 900s
glm-flash base  p60.5: 3 timed-out attempt(s); recorded 0/2 -> 900s 0/2  timeout after 900s
glm-flash pos   p60.5: 2 timed-out attempt(s); recorded 0/2 -> 900s 0/2  timeout after 900s
```

A separate replay at 2400 s was still running when its subprocess was killed, i.e.
`57.5` exceeds **40 min** for the model's code. The candidates are not merely
"one budget short": their algorithms are one to two orders of magnitude too slow.
Raising the cap therefore converts **none** of them into passes, and the timeout
class is a genuine run-time (algorithmic-efficiency) failure, not a hidden win.
