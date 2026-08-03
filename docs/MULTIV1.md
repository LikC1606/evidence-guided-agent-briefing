# EGAB MULTIV1

`MULTIV1` is an exploratory multi-prior extension of the latent scientific
prior compiler. It asks the Prior Compiler to produce two to five distinct
candidate belief states from one frozen evidence snapshot, then compiles each
candidate independently with the existing latent-prior compiler.

The candidates are not algorithms or a fixed route list. Each candidate is a
different set of source-grounded latent scientific properties. The downstream
research agent receives all admissible candidates at task start and may compare,
merge, modify, or reject them while keeping its hypothesis space open.

## Contract

- Candidate input: `egab.multiv1_prior_candidate.v1`
- Frozen output: `egab.multiv1_prior_portfolio.v1`
- Version label: `MULTIV1`
- Candidate count: 2--5
- Properties per candidate: 1--5
- Prior timing: startup-frozen
- Online updates: forbidden
- Selection: agent-side comparison or merge; no endpoint-based controller selection

Each candidate is compiled separately. There is no averaged probability vector
across candidates. If fewer than two candidates pass the existing latent-prior
quality gates, the portfolio is marked `abstain`.

## Workflow

Generate the candidate portfolio with one isolated Prior Compiler call:

```powershell
python egab.py multiv1-generate `
  --task-contract <task_contract.json> `
  --sources <retained_sources_dir> `
  --workspace <compiler_workspace>
```

The compiler writes `evidence_candidates.json` and
`multiv1_candidate.json` to the workspace. Compile and render the frozen
portfolio after the evidence snapshot has been audited:

```powershell
python egab.py multiv1-compile `
  --task-contract <task_contract.json> `
  --evidence <evidence.json> `
  --candidate <multiv1_candidate.json> `
  --output <multiv1_output>
```

The output contains:

- `prior_portfolio.json`: all independently compiled candidate priors;
- `prior_portfolio.md`: the advisory agent-facing representation;
- `multiv1_manifest.json`: hashes and readiness metadata.

`MULTIV1` is not a replacement for the existing single-prior confirmatory
protocol. It changes the startup treatment from one frozen belief state to a
portfolio and therefore requires a separately frozen ablation and budget.
