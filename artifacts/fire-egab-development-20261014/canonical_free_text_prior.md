# Evidence-Guided Experiment Planning Evidence Brief

This document is an advisory summary of the same reviewed source material
used to construct the structured prior. It changes attention, not the
legal hypothesis or action space. The task contract and valid observations
override every suggestion below; outside routes remain legal.

Objective: Verify the statement within the original FIRE budget.

Before each decision, read the task program, current feedback, and the
execution contract. The declared budget is 5 FIRE decision steps,
with finalization rule: At the original mandatory-finalization call output True or False.
Use a shared reference and matched contrasts when they are legal, reserve
a challenge or held-out check when affordable, and record uncertainty rather
than inventing a missing mechanism.

## Evidence Summary

Evidence thread 1: The task exposes entity and relation alignment. Sources (FEVER: a Large-scale Dataset for Fact Extraction and VERification) support this local expectation: Evidence must refer to the statement's entity and relation before it can support the statement. A competing explanation is that A relevant-looking result concerns a namesake, a different entity, or a different relation. Transfer is high reliable, with moderate task fit and high uncertainty.
Use the thread when The statement names an entity or relation that can be confused with another. The cheapest discriminating measurement is to Inspect the subject and relation of a retrieved passage; if ambiguous, issue a query that distinguishes the competing entities or relations (cost 1); look for A passage identifies the relevant entity and asserts the relation under investigation. Weaken or reject it when The passage's subject or relation differs from the statement's, despite similar keywords. Abstain when A snippet does not establish which entity or relation it concerns.

Evidence thread 2: The task exposes material fact and qualifier coverage. Sources (FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation) support this local expectation: Support for one part of a statement does not establish its other material facts or qualifiers. A competing explanation is that The passages support a nearby fact while a date, quantity, location, comparison, or other material clause remains unsupported or contradicted. Transfer is high reliable, with moderate task fit and high uncertainty.
Use the thread when The statement contains multiple facts or a material qualifier. The cheapest discriminating measurement is to Identify the material information units of the statement and match each to a passage; query the most consequential unresolved unit (cost 1); look for The relevant passages cover the material information units without dropping a qualifier. Weaken or reject it when A material information unit has contradictory evidence, or support covers only a different or weaker statement. Abstain when The available passages leave a material information unit unresolved.

Evidence thread 3: The task exposes explicit counterevidence and uncertainty. Sources (FEVER: a Large-scale Dataset for Fact Extraction and VERification) support this local expectation: Irrelevant or uninformative retrieval leaves the evidential question unresolved; it does not by itself refute the statement. A competing explanation is that The observed evidence explicitly contradicts a material part of the statement under matching conditions. Transfer is high reliable, with moderate task fit and high uncertainty.
Use the thread when Retrieval is inconclusive, partial, or contains apparently incompatible claims. The cheapest discriminating measurement is to If evidence is ambiguous or incompatible, choose a query that separates support, explicit contradiction, and missing information; cite the decisive passage (cost 1); look for A passage states an incompatible fact, or additional evidence resolves the missing information. Weaken or reject it when A relevant passage provides explicit counterevidence rather than merely failing to mention the statement. Abstain when No observed passage establishes support or an explicit contradiction.

## Working Boundary

Choose the affordable measurement that most clearly separates a relevant
explanation from its alternative. Do not infer a nonlinear shape from one
contrast, do not repeat a contradicted idea without a recorded reason, and
finish when the execution contract requires finalization. The complete
equation, hypothesis, and measurement spaces remain open.

The evidence was reviewed before execution. A proxy review is not human
validation, and post-run outcomes must not be used to rewrite this brief
for the same comparison.

## Sources

- FEVER: a Large-scale Dataset for Fact Extraction and VERification (https://aclanthology.org/N18-1074.pdf)
- FActScore: Fine-grained Atomic Evaluation of Factual Precision in Long Form Text Generation (https://aclanthology.org/2023.emnlp-main.741.pdf)
