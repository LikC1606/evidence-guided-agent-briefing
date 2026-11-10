Deliverable: Decide whether evidence-constrained minimal action corrections are a distinctive and feasible EGAB research direction.
Target: frozen EGAB ALFWorld 7B/14B public trajectory receipts; small prospective next-action probes.
Constraints: no hidden state/answers as online inputs; no manipulated errors reported as natural errors; bounded root-scheduled local GPU; isolated output; no main-repo edits.

- N1: Do SAG, CRITIC, Self-Refine and intervention-prevention work already implement the claimed intervention mechanism? Read original method/limitations sections; reject mere action fallback and evidence fields as novelty.
- N2: Do actual public receipts contain identifiable naturally wrong and clearly justified correct proposed actions? Scan all fixed receipts and freeze deterministic cases before generating anything.
- N3: Can constrained patches preserve justified actions while correcting explicit public contradictions better than free critique or simply keeping the action? Run frozen model comparisons and native CPU replay if possible; do not equate admissibility with utility.

Initial hypothesis: only permit edits when a cited public observation falsifies a prerequisite of the proposed action; preserve the original proposal otherwise. This is a candidate, not an established new algorithm.
