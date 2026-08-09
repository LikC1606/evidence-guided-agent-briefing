# Evidence-Guided Experiment Planning Prior

<!-- prior_bundle_hash: sha256:f49db30e7e23416e25846424741db39986d919d288930a7cec8a6c08820377f7 -->

Objective: Use three public calibration rounds to improve a sparse CPU Yelp rating classifier without narrowing the legal train.py action space.

This is a source-grounded soft prior. Keep the complete legal hypothesis
and action spaces open. Observations and the task contract override this
document. Use routes outside these cards when feedback supports them.

## Runtime Contract

- Read before every decision: AGENTS.md; task_context.json; public feedback history supplied by the runner.
- Budget: 3 autoresearch candidate rounds.
- Finalization: After round 3, retain the best public-calibration candidate and stop before the verifier-only endpoint is opened.
- Preserve a common reference and use matched contrasts when feasible.
- The experiment harness records card state changes and observation references in a verifier-side ledger.
- Reserve a challenge or held-out check when the budget permits.

## Prior Cards

### Y001: Candidate route: NB log-count-ratio weighting before a sparse discriminative classifier.

- Sources: S001.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: A multiclass one-vs-rest adaptation of binarized NB log-count-ratio features with word unigrams and bigrams may improve public rating accuracy over the current raw TF-IDF SGD baseline.
- Rival: The binary-sentiment NBSVM result may not transfer to five ordered ratings, and the multiclass adaptation or reduced count information may lower accuracy.
- Applicability: The task remains sparse review-text classification; The candidate fits the 180-second CPU ceiling and five-class output contract.
- Cheapest test: Implement one bounded NBSVM-style candidate, preserving anonymous evaluation output and changing no data or checker files. (cost 1); expect A public calibration gain over the active candidate supports retaining the route; a tie, loss, invalid output, or timeout contradicts it for this round..
- Falsify with: Public calibration accuracy does not exceed the active candidate; The multiclass implementation is invalid, times out, or exceeds memory; A simpler sparse linear candidate yields a larger matched gain.
- Abstain when: The remaining round budget cannot implement and validate the multiclass transformation; The active train.py has already tested an equivalent NB log-ratio representation.

### Y002: Candidate route: compare sparse linear classifier families and regularization under the same features.

- Sources: S001, S003.
- Transfer: source reliability high; task fit moderate; uncertainty moderate.
- Claim: For full-length high-dimensional reviews, a controlled LinearSVC, logistic-regression, or ComplementNB comparison may find a better accuracy-time trade-off than the current SGD configuration.
- Rival: The current averaged SGD log-loss model may already be better calibrated to this 15,000-row five-class subset, while alternative solvers may be slower or overfit.
- Applicability: The active representation remains a scipy sparse matrix; The model can emit or deterministically convert scores to five finite probabilities.
- Cheapest test: Change one classifier family or regularization setting while holding the active vectorizer and output formatting fixed. (cost 1); expect A valid public accuracy gain within the CPU ceiling identifies a useful solver route without attributing the gain to changed features..
- Falsify with: Accuracy ties or declines under a controlled solver change; The solver times out, densifies the matrix, or produces invalid probability rows.
- Abstain when: The active implementation already tested the same solver and regularization; The proposal changes features and classifier simultaneously so attribution is impossible.

### Y003: Candidate route: add a capped character-boundary n-gram channel alongside word features.

- Sources: S002.
- Transfer: source reliability high; task fit moderate; uncertainty high.
- Claim: A bounded char_wb TF-IDF channel may add spelling, morphology, punctuation, and word-shape distinctions that the current word-only representation misses.
- Rival: Character features may duplicate word evidence, dilute the classifier, or exceed the CPU and memory budget without improving rating accuracy.
- Applicability: The candidate keeps all matrices sparse; The feature cap is explicit and fits the CPU memory budget.
- Cheapest test: Combine the active word representation with one capped char_wb range, keeping the classifier and final parser contract fixed. (cost 1); expect A public gain within the time ceiling supports the complementary channel; a tie, loss, or timeout rejects this configuration..
- Falsify with: Public accuracy does not improve; Training time or memory becomes invalid; A word-only control matches the gain.
- Abstain when: The active implementation already includes an equivalent character channel; The remaining budget cannot isolate the character-feature change.

### Y004: Guardrail and challenge route: preserve sparse word bigrams unless a controlled public test supports added complexity or removal.

- Sources: S001, S002, S003.
- Transfer: source reliability high; task fit moderate; uncertainty moderate.
- Claim: Word unigrams plus bigrams are a strong low-cost reference for sentiment, while sparse feature caps and one-factor changes make three rounds more informative.
- Rival: The five-class Yelp subset may favor unigrams, trigrams, character features, or a joint feature/model change despite weaker attribution.
- Applicability: The active pipeline exposes word n-gram settings; At least one uncommitted round remains.
- Cheapest test: Use the active unigram-plus-bigram pipeline as a shared reference and spend at least one round on a controlled challenge outside the highest-priority route if budget permits. (cost 1); expect Matched public feedback distinguishes a robust reference from unnecessary or harmful complexity..
- Falsify with: A controlled unigram-only or alternative n-gram candidate improves accuracy; The reference exceeds the time ceiling; A repeated valid contradiction favors an outside-card route.
- Abstain when: No round remains after testing a higher-value unresolved route; The active implementation no longer has separable feature and classifier controls.

## Decision Rule

1. Mark inapplicable cards dormant before allocating measurements.
2. Prefer the affordable experiment that best separates an important unresolved claim from its rival.
3. Do not continue a supported card without residual, challenge, or interaction evidence.
4. Demote or retire a card after valid contradictory feedback; do not repeat it without a recorded reason.
5. Do not assign a nonlinear shape or interaction without an identifiable design.
6. Finalize when required and record unresolved uncertainty instead of issuing another experiment.

## Sources

- S001: Wang and Manning (2012), Baselines and Bigrams. https://aclanthology.org/P12-2018/
- S002: scikit-learn 1.7 text feature extraction documentation. https://scikit-learn.org/1.7/modules/feature_extraction.html
- S003: scikit-learn 1.7 sparse text classification example. https://scikit-learn.org/1.7/auto_examples/text/plot_document_classification_20newsgroups.html
