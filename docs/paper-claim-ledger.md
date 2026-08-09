# Paper Claim Ledger

This ledger is the source of truth for the simplified Evidence-Guided
Experiment Planning paper. Every empirical sentence must map to a supported
row, a development row with its boundary, or a planned row.

## Status Labels

| Status | Meaning |
|---|---|
| `supported` | The repository contains an artifact or result sufficient for the claim as worded. |
| `development` | A real development observation exists, but it is too small or exploratory for a confirmatory claim. |
| `planned` | The claim requires a frozen matched evaluation that has not yet been completed. |
| `unsupported` | Do not make the claim in the paper. |

## Claim Ledger

| Claim | Status | Safe wording |
|---|---|---|
| The method is a source-grounded soft prior for scientific experiment planning. | `supported` | The method turns source-grounded cards into a task-visible planning document. |
| The prior leaves the legal equation and action spaces open. | `supported` as an artifact property | The document recommends tests and pivots but does not define a controller, candidate list, or equation menu. |
| Prior cards link claims to rivals and discriminating tests. | `supported` | Each card records role, transfer strength, claim, rival, cheapest test, and falsification condition. |
| Feedback overrides static prior text. | `supported` as a protocol property | The agent rereads task files and feedback before each decision; observations can demote a card. |
| The document changes information allocation. | `development` | The v10 pair is consistent with earlier card-triggered interaction testing, but replication is required. |
| v8c shows a positive endpoint direction. | `development` | Ten trials per arm showed 7/10 versus 5/10 exact and mean RMSLE 0.1396 versus 0.2231; Fisher two-sided `p=0.6499`. |
| v9 exposes a failure mode in all-pairs interaction guidance. | `development` | A one-pair diagnostic motivated the card-triggered interaction rule. |
| v10 demonstrates a mechanism-development success case. | `development` | One matched pair completed the targeted `2x2` contrast and recovered the benchmark structure. |
| The hardened Yelp v2 autoresearch process completed without agent-visible calibration labels or premature endpoint access. | `supported` as a process property | Nine matched arms and 27 proposals completed before the separate endpoint scorer ran; the post-endpoint hash audit passed. |
| Structured priors outperform evidence-equivalent prose on hardened Yelp. | `unsupported` | Across three matched repeats, the mean accuracy delta was `-0.000533` with wins/ties/losses `1/0/2`; report this as mixed. |
| The skill can be executed on a second task surface. | `development` | The CPU Yelp pilot validates execution and isolation on text classification, not beneficial cross-task transfer. |
| The skill improves endpoint quality across tasks. | `planned` | Requires independent task instances, matched repeats, frozen priors, and complete curation. |
| The skill improves endpoint quality universally. | `unsupported` | Do not claim universal superiority. |
| The skill generalizes beyond ActiveSciBench-Chem. | `planned` | Requires a separate task family with the same document-only intervention and matched evaluation. |
| Automatic card generation is reliable. | `planned` | Requires a separate study of card construction quality and cost. |
| Model-assisted review is independent human validation. | `unsupported` | Call it proxy review; human review is optional and was waived for Yelp v2. |
| Current treatment outcomes may revise the treatment prior. | `unsupported` | Post-run analysis must not rewrite the prior for the same comparison. |
| The old five-arm policy-IR experiment is the main evidence for this paper. | `unsupported` | Treat it as repository history or a separate future study. |

## Required Evidence Before Upgrading Planned Claims

| Claim to upgrade | Minimum requirement |
|---|---|
| Confirmatory endpoint effect | A pre-registered set of independent task instances with at least three matched repeats per instance, identical model/tool/budget, and complete exclusion logs. |
| Information-allocation effect | Round-level records showing factor coverage, matched contrasts, interaction tests, redundant measurements, and feedback-based pivots. |
| Source-grounded content effect | Native, evidence-guided, and preferably same-format placebo arms with the prior frozen before execution. |
| Cross-task generalization | A second task family with its own source cards and no benchmark-specific leakage. |
| Card-construction reliability | Outcome-independent repeat construction or blinded proxy/human audit with explicit agreement and failure analysis. |

## Writing Rule

Use endpoint language only for endpoint tables. Use mechanism language for
measurement allocation and feedback behavior. Label v8c, v9, v10, and Yelp v2
as development evidence every time they appear. Do not pool them with future
confirmatory runs without preserving study identifiers and analysis rules.
