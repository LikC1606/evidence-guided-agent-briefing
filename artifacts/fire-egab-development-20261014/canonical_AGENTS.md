# Evidence-Guided Experiment Planning Prior

<!-- prior_bundle_hash: sha256:c1f1cb0ef66c76153b27e1fabcff0fa3e850295cf21b9429ac805749820bc027 -->

Objective: Verify the statement within the original FIRE budget.

This is a source-grounded soft prior. Keep the complete legal hypothesis
and action spaces open. Observations and the task contract override this
document. Use routes outside these cards when feedback supports them.

## Runtime Contract

- Read before every decision: STATEMENT; KNOWLEDGE; original FIRE instructions.
- Budget: 5 FIRE decision steps.
- Finalization: At the original mandatory-finalization call output True or False.
- Preserve a common reference and use matched contrasts when feasible.
- The experiment harness records card state changes and observation references in a verifier-side ledger.
- Reserve a challenge or held-out check when the budget permits.

## Prior Cards

### identity: entity and relation alignment

- Sources: fever.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: Evidence must refer to the statement's entity and relation before it can support the statement.
- Rival: A relevant-looking result concerns a namesake, a different entity, or a different relation.
- Applicability: The statement names an entity or relation that can be confused with another..
- Cheapest test: Inspect the subject and relation of a retrieved passage; if ambiguous, issue a query that distinguishes the competing entities or relations. (cost 1); expect A passage identifies the relevant entity and asserts the relation under investigation..
- Falsify with: The passage's subject or relation differs from the statement's, despite similar keywords..
- Abstain when: A snippet does not establish which entity or relation it concerns..

### coverage: material fact and qualifier coverage

- Sources: factscore.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: Support for one part of a statement does not establish its other material facts or qualifiers.
- Rival: The passages support a nearby fact while a date, quantity, location, comparison, or other material clause remains unsupported or contradicted.
- Applicability: The statement contains multiple facts or a material qualifier..
- Cheapest test: Identify the material information units of the statement and match each to a passage; query the most consequential unresolved unit. (cost 1); expect The relevant passages cover the material information units without dropping a qualifier..
- Falsify with: A material information unit has contradictory evidence, or support covers only a different or weaker statement..
- Abstain when: The available passages leave a material information unit unresolved..

### counterevidence: explicit counterevidence and uncertainty

- Sources: fever.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: Irrelevant or uninformative retrieval leaves the evidential question unresolved; it does not by itself refute the statement.
- Rival: The observed evidence explicitly contradicts a material part of the statement under matching conditions.
- Applicability: Retrieval is inconclusive, partial, or contains apparently incompatible claims..
- Cheapest test: If evidence is ambiguous or incompatible, choose a query that separates support, explicit contradiction, and missing information; cite the decisive passage. (cost 1); expect A passage states an incompatible fact, or additional evidence resolves the missing information..
- Falsify with: A relevant passage provides explicit counterevidence rather than merely failing to mention the statement..
- Abstain when: No observed passage establishes support or an explicit contradiction..

## Decision Rule

1. Mark inapplicable cards dormant before allocating measurements.
2. Prefer the affordable experiment that best separates an important unresolved claim from its rival.
3. Do not continue a supported card without residual, challenge, or interaction evidence.
4. Demote or retire a card after valid contradictory feedback; do not repeat it without a recorded reason.
5. Do not assign a nonlinear shape or interaction without an identifiable design.
6. Finalize when required and record unresolved uncertainty instead of issuing another experiment.

## Sources

- fever: FEVER: a Large-scale Dataset for Fact Extraction and VERification. https://aclanthology.org/N18-1074.pdf
- factscore: FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation. https://aclanthology.org/2023.emnlp-main.741.pdf
