# EGAB Living Prior V2

Living Prior V2 is the dynamic successor to the frozen EGAB-Lite treatment. It
keeps the research agent's hypothesis space open while updating source-grounded
knowledge between rounds.

The old EGAB-Lite contracts and PO8/PO15 artifacts remain unchanged. They are
static-prior experiments and must not be reported as evidence for this dynamic
variant.

## Knowledge Unit

Each downloaded paper contributes a `Literature Delta Card`:

```text
task context
baseline -> modification
reported and normalized effect
mechanism: why the effect occurred
applicability conditions
failure conditions
paper URL, exact locator, and downloaded-artifact SHA-256
uncertainty
```

The system preserves this relation per paper. It does not merge baselines,
modifications, and mechanisms into an untraceable summary.

## Two Update Timescales

For an operator `k`, literature defines a Normal effect prior:

```text
theta_k ~ Normal(mu_k, sigma_k^2)
g_t | theta_k ~ Normal(theta_k, v_t)
```

Paper effects and task observations are combined by precision weighting:

```text
tau_next = 1 / sigma_k^2 + sum_t 1 / v_t
mu_next  = (mu_k / sigma_k^2 + sum_t g_t / v_t) / tau_next
```

New papers update the literature component. Attributed experiments update the
task-local predictive likelihood. The two statistics remain separate so one
experiment cannot be counted again as literature evidence.

Task-result normalized gain is recomputed from the baseline value, candidate
value, and metric direction before updating. For decreasing metrics such as
NMSE, round `t` uses the scale-free relative reduction
`clip((m_(t-1) - m_t) / max(abs(m_(t-1)), 1e-12), -1, 1)`. The first round uses
the frozen starter as `m_(t-1)`. This prevents a large late-round improvement
from collapsing numerically merely because the starter error was much larger.
The first-round gain is explicitly treated as a weak predictive association:
its variance is inflated by 100 because improvement over a starter also includes
generic agent fitting. It is not interpreted as a causal effect of the cited
paper. Later round-over-round observations remain predictive evidence, not
causal identification.

V2 also retains an immutable task-evidence ledger. Each entry records the
hypothesis, attributed operator, measured change, uncertainty, mechanism
assessment, and failure analysis. The posterior is therefore backed by
agent-visible scientific memory rather than acting as an unexplained score.

Agent-visible execution contracts are treatment-masked. They expose whether a
prior is mounted, because that fact is inherent in the available files, but do
not expose arm names, static-versus-dynamic labels, or online-update flags.
Static and Dynamic therefore receive identical round-one execution metadata
when their initial prior is identical; later differences come from the mounted
evidence state rather than an arm-label demand characteristic.

Every update records hashes of the previous prior, input card or observation,
next prior, and previous update. A validator replays the transition.

## Open Search

The generation distribution is conceptually:

```text
q_t(h) = epsilon q_native(h) + (1 - epsilon) q_knowledge,t(h), epsilon > 0
```

Therefore, for every native-supported region `A`:

```text
q_t(A) >= epsilon q_native(A) > 0
```

This support statement is currently a modeling assumption, not a mechanically
sampled runtime guarantee. The implementation enforces the observable part of
the contract: no controller candidate set, no controller reranking, permission
to reject every card, and permission to introduce an unlisted operator. The
`native_base_mass` field records the intended mixture semantics, but local Codex
does not expose a decoder-level sampler that can verify the exact `epsilon`
mixture. Paper claims must distinguish this audited open-generation protocol
from a proven implementation of the sampling inequality.

The controller provides no candidate set and performs no reranking. Delta Cards
are optional research operators supplied before generation. DeepScientist or
AutoResearch may adopt, adapt, or reject them and may introduce a previously
unlisted operator. Attribution is declared only after open generation.
Posterior values are labelled as uncertain predictive memory, never as a route
ranking or a command to repeat the largest value.

## Round Loop

```text
download paper -> extract and validate Delta Card -> compile/update Living Prior
    -> mount identical read-only context for the research agent
    -> generate one open-space hypothesis and attribution trace
    -> run and evaluate the experiment
    -> update the task-local posterior
    -> repeat
```

DeepScientist binds each submitted hypothesis in two short stages. The first
patch writes the final method, ledger, and complete attribution trace with a
64-zero temporary hash. One read-only command then validates syntax and JSON
and computes SHA-256 from the method's final raw bytes. A second patch may
change only `hypothesis_sha256`. The controller accepts completion only after
the trace and final method hash match.

A literature refresh is eligible only after public gain is non-improving or
below a preregistered stagnation threshold while target headroom remains. Merely
being above the target no longer triggers an unrelated paper insertion.

The same mount format is used for DeepScientist and AutoResearch. It contains
`living_prior.json`, `RESEARCH_CONTEXT.md`, and `context_manifest.json` under
`egab_prior/`.

## CLI

```bash
python scripts/living_prior_cli.py validate-card \
  --card delta_card.json --artifact paper.pdf

python scripts/living_prior_cli.py compile \
  --cards cards.json --task-id TASK \
  --task-context "task description" --output living_prior.json

python scripts/living_prior_cli.py mount \
  --prior living_prior.json --workspace run/workspace \
  --framework deepscientist

python scripts/living_prior_cli.py update-task \
  --prior living_prior.json --trace living_prior_agent_trace.json \
  --observation observation.json --output-prior living_prior.next.json \
  --output-update update.json

python scripts/living_prior_cli.py ingest-literature \
  --prior living_prior.next.json --card new_delta_card.json \
  --previous-update update.json --output-prior living_prior.refreshed.json \
  --output-update literature_update.json
```

## Evaluation

The clean primary arms are `Native`, `Static literature prior`, `Dynamic EGAB`,
and a smaller `Shuffled/mismatched knowledge` diagnostic. Report best score at
budget, area under best-so-far, first-round gain, post-failure recovery,
predicted-versus-realized gain calibration, completion rate, time, and tokens.

This implementation establishes the dynamic contracts and update loop. It does
not yet provide a completed efficacy campaign. When a stagnating round emits an
unmatched, non-empty literature question, the controller can search OpenAlex,
Crossref, and arXiv, try up to three open-PDF candidates, extract a Delta Card,
reject partial or unsupported sources, validate its quote and PDF hash, and mount
an accepted update in the next round. Search remains event-triggered rather than
periodic.
