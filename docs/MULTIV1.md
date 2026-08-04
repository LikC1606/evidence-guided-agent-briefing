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
- Selection: agent-side discriminating tests; no probability-weighted model ensemble

Each candidate is compiled separately. There is no averaged probability vector
across candidates. If fewer than two candidates pass the existing latent-prior
quality gates, the portfolio is marked `abstain`.

Each candidate must also contribute at least one decision-separating observable
implication. Different IDs, titles, or nested scientific descriptions are not
enough when the same feasible observation would test every candidate in the
same way.

## Downstream use policy

MULTIV1 probabilities are beliefs about latent scientific states. They are not
model, feature, prediction, action-value, or ensemble weights.

Before editing the task method, the downstream agent must group operationally
equivalent candidates and record one discriminating observation and rejection
condition for each live comparison class. It should then test one low-cost,
information-rich route at a time. Implementing every candidate simultaneously
destroys attribution and can dilute a strong candidate with weak ones.

Task-visible feedback may guide later experiments, but it must not rewrite the
frozen portfolio. Every round must preserve the best valid incumbent: a worse
candidate result is retained as negative evidence and must not overwrite the
best method. Candidate implementations may be merged only after separate
evidence supports complementarity and the merged method improves under the
unchanged evaluation contract.

For matched ablations, every arm must use the same downstream controller and
incumbent rule. Hard-coding different model or feature schedules by arm tests
controller policies rather than startup priors.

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
See `references/multiv1-prior-use.md` for the agent-side use protocol.
