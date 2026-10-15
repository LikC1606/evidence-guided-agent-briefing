Source-grounded soft prior for factual verification. Observed evidence and the task override this advice. All original queries and final answers remain legal.

identity: entity and relation alignment
Claim: Evidence must refer to the statement's entity and relation before it can support the statement.
Rival: A relevant-looking result concerns a namesake, a different entity, or a different relation.
Applies when: The statement names an entity or relation that can be confused with another.
Test: Inspect the subject and relation of a retrieved passage; if ambiguous, issue a query that distinguishes the competing entities or relations.
Expect: A passage identifies the relevant entity and asserts the relation under investigation.
Falsification: The passage's subject or relation differs from the statement's, despite similar keywords.
Leave unresolved when: A snippet does not establish which entity or relation it concerns.
Source: fever. Transfer to this agent is unverified.

coverage: material fact and qualifier coverage
Claim: Support for one part of a statement does not establish its other material facts or qualifiers.
Rival: The passages support a nearby fact while a date, quantity, location, comparison, or other material clause remains unsupported or contradicted.
Applies when: The statement contains multiple facts or a material qualifier.
Test: Identify the material information units of the statement and match each to a passage; query the most consequential unresolved unit.
Expect: The relevant passages cover the material information units without dropping a qualifier.
Falsification: A material information unit has contradictory evidence, or support covers only a different or weaker statement.
Leave unresolved when: The available passages leave a material information unit unresolved.
Source: factscore. Transfer to this agent is unverified.

counterevidence: explicit counterevidence and uncertainty
Claim: Irrelevant or uninformative retrieval leaves the evidential question unresolved; it does not by itself refute the statement.
Rival: The observed evidence explicitly contradicts a material part of the statement under matching conditions.
Applies when: Retrieval is inconclusive, partial, or contains apparently incompatible claims.
Test: If evidence is ambiguous or incompatible, choose a query that separates support, explicit contradiction, and missing information; cite the decisive passage.
Expect: A passage states an incompatible fact, or additional evidence resolves the missing information.
Falsification: A relevant passage provides explicit counterevidence rather than merely failing to mention the statement.
Leave unresolved when: No observed passage establishes support or an explicit contradiction.
Source: fever. Transfer to this agent is unverified.

Within the original search budget, pursue the most consequential unresolved distinction. Revise earlier assessments when new evidence undermines them. At mandatory finalization give the original True/False answer and retain uncertainty.
