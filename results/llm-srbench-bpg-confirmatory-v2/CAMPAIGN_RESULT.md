# EGAB LLM-SRBench Confirmatory Campaign

## Outcome

The preregistered success rule passed.

- Literature Prior vs Native: 12/12 first-round wins, mean paired log10 gain 0.7691, median 0.0131.
- Literature Prior vs Evidence Only: 11/11 estimable first-round wins, mean 0.7931, median 0.0099.
- First-round valid rate: Literature Prior 12/12, Native 12/12, Evidence Only 11/12.
- Complete three-arm blocks: 11, above the required minimum of 10.

The geometric-mean NMSE ratio is 5.88x versus Native and 6.21x versus Evidence Only. These large means are driven mainly by BPG1 and BPG6; the corresponding median ratios are only 1.031x and 1.023x. The effect is therefore directionally consistent but strongly heterogeneous.

## Primary Results

| Block | Task | Framework | log10 gain vs Native | log10 gain vs Evidence |
|---|---|---|---:|---:|
| 01 | BPG12 | DeepScientist | 0.009852 | 0.009852 |
| 02 | BPG2 | AutoResearch | 0.003706 | 0.004622 |
| 03R | BPG6 | DeepScientist | 1.372780 | 1.372780 |
| 04 | BPG18 | AutoResearch | 0.006235 | 0.006235 |
| 05R | BPG1 | DeepScientist | 2.757199 | 2.757199 |
| 06 | BPG9 | AutoResearch | 0.506700 | 0.001002 |
| 07 | BPG12 | AutoResearch | 0.000166 | 0.000354 |
| 08 | BPG2 | DeepScientist | 0.000239 | 0.000239 |
| 09 | BPG6 | AutoResearch | 3.558674 | 3.558674 |
| 10R | BPG18 | DeepScientist | 0.000916 | unavailable |
| 11 | BPG1 | AutoResearch | 0.996838 | 0.996838 |
| 12 | BPG9 | DeepScientist | 0.016304 | 0.016304 |

Both frameworks reproduce the positive first-round direction. DeepScientist is 6/6 versus Native and 5/5 estimable versus Evidence Only. AutoResearch is 6/6 for both comparisons.

## Mechanism

The Literature arm tested the frozen property in every block: 8 outcomes supported it, 2 rejected it, and 2 were inconclusive. Its first equation family differed from both valid control families in 9 of 11 evaluable three-arm blocks. Strong cases were interpretable: BPG1 and BPG6 moved from quadratic density laws to cubic or time-dependent mechanisms before either control did.

This is evidence for a startup prior, not a fixed candidate list. Every task retained `open_equation_program`; the prior supplied a probabilistic scientific property and a matched falsification target, while the agent generated and fit the equation.

## Two-Round Behavior

The best-so-far two-round area remains positive: mean log10 gain 0.7021 versus Native and 0.7486 versus Evidence Only. Final round-2 performance is less consistent. Literature wins 8/11 available comparisons against Native but only 3/7 against Evidence Only; the median final gain versus Evidence is slightly negative.

The defensible claim is therefore that EGAB improves the first hypothesis and early search efficiency. It does not establish a higher final ceiling after controls receive another feedback round.

## Uncertainty

The 95% block-bootstrap intervals for mean log10 gain are [0.1720, 1.4819] versus Native and [0.1303, 1.5659] versus Evidence Only. A more conservative six-task cluster bootstrap gives [0.0463, 1.5901] and [0.0051, 1.5482]. All six task-cluster effects are positive for both comparisons; the one-sided exact sign p-value is 0.015625.

These are sensitivity analyses. The frozen protocol uses a descriptive success rule and the campaign covers one population-growth domain, six tasks, two frameworks, and one nominal model.

## Integrity And Limitations

- All 36 result trial references are unique and match their manifest arm, framework, task, and first-round NMSE.
- No hidden feedback or target expression was exposed to an agent.
- Block 10 failed before any agent action because the frozen provider returned HTTP 503 to all three arms. The failure is preserved; 10R used a prospectively documented symmetric provider failover.
- Evidence Only was invalid in Block 10R, so that one incremental comparison is unavailable.
- The endpoint failover is a reproducibility limitation even though model name, reasoning level, code, tasks, arms, and within-block provider were held fixed.
- One replicate per task-framework-arm and a single scientific domain are not enough for a broad general-agent claim.

Machine-readable statistics and block links are in `CAMPAIGN_RESULT.json`; raw outcomes remain in each `BLOCK_*_RESULT.json` and all failed trials are preserved.
