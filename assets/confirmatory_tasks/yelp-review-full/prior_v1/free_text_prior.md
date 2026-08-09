# Evidence-Guided Experiment Planning Evidence Brief

This document is an advisory summary of the same reviewed source material
used to construct the structured prior. It changes attention, not the
legal hypothesis or action space. The task contract and valid observations
override every suggestion below; outside routes remain legal.

Objective: Use three public calibration rounds to improve a sparse CPU Yelp rating classifier without narrowing the legal train.py action space.

Before each decision, read the task program, current feedback, and the
execution contract. The declared budget is 3 autoresearch candidate rounds,
with finalization rule: After round 3, retain the best public-calibration candidate and stop before the verifier-only endpoint is opened.
Use a shared reference and matched contrasts when they are legal, reserve
a challenge or held-out check when affordable, and record uncertainty rather
than inventing a missing mechanism.

## Evidence Summary

Evidence thread 1: The task exposes Candidate route: NB log-count-ratio weighting before a sparse discriminative classifier. Sources (Wang and Manning (2012), Baselines and Bigrams) support this local expectation: A multiclass one-vs-rest adaptation of binarized NB log-count-ratio features with word unigrams and bigrams may improve public rating accuracy over the current raw TF-IDF SGD baseline. A competing explanation is that The binary-sentiment NBSVM result may not transfer to five ordered ratings, and the multiclass adaptation or reduced count information may lower accuracy. Transfer is high reliable, with moderate task fit and high uncertainty.
Use the thread when The task remains sparse review-text classification; The candidate fits the 180-second CPU ceiling and five-class output contract. The cheapest discriminating measurement is to Implement one bounded NBSVM-style candidate, preserving anonymous evaluation output and changing no data or checker files (cost 1); look for A public calibration gain over the active candidate supports retaining the route; a tie, loss, invalid output, or timeout contradicts it for this round. Weaken or reject it when Public calibration accuracy does not exceed the active candidate; The multiclass implementation is invalid, times out, or exceeds memory; A simpler sparse linear candidate yields a larger matched gain. Abstain when The remaining round budget cannot implement and validate the multiclass transformation; The active train.py has already tested an equivalent NB log-ratio representation.

Evidence thread 2: The task exposes Candidate route: compare sparse linear classifier families and regularization under the same features. Sources (Wang and Manning (2012), Baselines and Bigrams, scikit-learn 1.7 sparse text classification example) support this local expectation: For full-length high-dimensional reviews, a controlled LinearSVC, logistic-regression, or ComplementNB comparison may find a better accuracy-time trade-off than the current SGD configuration. A competing explanation is that The current averaged SGD log-loss model may already be better calibrated to this 15,000-row five-class subset, while alternative solvers may be slower or overfit. Transfer is high reliable, with moderate task fit and moderate uncertainty.
Use the thread when The active representation remains a scipy sparse matrix; The model can emit or deterministically convert scores to five finite probabilities. The cheapest discriminating measurement is to Change one classifier family or regularization setting while holding the active vectorizer and output formatting fixed (cost 1); look for A valid public accuracy gain within the CPU ceiling identifies a useful solver route without attributing the gain to changed features. Weaken or reject it when Accuracy ties or declines under a controlled solver change; The solver times out, densifies the matrix, or produces invalid probability rows. Abstain when The active implementation already tested the same solver and regularization; The proposal changes features and classifier simultaneously so attribution is impossible.

Evidence thread 3: The task exposes Candidate route: add a capped character-boundary n-gram channel alongside word features. Sources (scikit-learn 1.7 text feature extraction documentation) support this local expectation: A bounded char_wb TF-IDF channel may add spelling, morphology, punctuation, and word-shape distinctions that the current word-only representation misses. A competing explanation is that Character features may duplicate word evidence, dilute the classifier, or exceed the CPU and memory budget without improving rating accuracy. Transfer is high reliable, with moderate task fit and high uncertainty.
Use the thread when The candidate keeps all matrices sparse; The feature cap is explicit and fits the CPU memory budget. The cheapest discriminating measurement is to Combine the active word representation with one capped char_wb range, keeping the classifier and final parser contract fixed (cost 1); look for A public gain within the time ceiling supports the complementary channel; a tie, loss, or timeout rejects this configuration. Weaken or reject it when Public accuracy does not improve; Training time or memory becomes invalid; A word-only control matches the gain. Abstain when The active implementation already includes an equivalent character channel; The remaining budget cannot isolate the character-feature change.

Evidence thread 4: The task exposes Guardrail and challenge route: preserve sparse word bigrams unless a controlled public test supports added complexity or removal. Sources (Wang and Manning (2012), Baselines and Bigrams, scikit-learn 1.7 text feature extraction documentation, scikit-learn 1.7 sparse text classification example) support this local expectation: Word unigrams plus bigrams are a strong low-cost reference for sentiment, while sparse feature caps and one-factor changes make three rounds more informative. A competing explanation is that The five-class Yelp subset may favor unigrams, trigrams, character features, or a joint feature/model change despite weaker attribution. Transfer is high reliable, with moderate task fit and moderate uncertainty.
Use the thread when The active pipeline exposes word n-gram settings; At least one uncommitted round remains. The cheapest discriminating measurement is to Use the active unigram-plus-bigram pipeline as a shared reference and spend at least one round on a controlled challenge outside the highest-priority route if budget permits (cost 1); look for Matched public feedback distinguishes a robust reference from unnecessary or harmful complexity. Weaken or reject it when A controlled unigram-only or alternative n-gram candidate improves accuracy; The reference exceeds the time ceiling; A repeated valid contradiction favors an outside-card route. Abstain when No round remains after testing a higher-value unresolved route; The active implementation no longer has separable feature and classifier controls.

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

- Wang and Manning (2012), Baselines and Bigrams (https://aclanthology.org/P12-2018/)
- scikit-learn 1.7 text feature extraction documentation (https://scikit-learn.org/1.7/modules/feature_extraction.html)
- scikit-learn 1.7 sparse text classification example (https://scikit-learn.org/1.7/auto_examples/text/plot_document_classification_20newsgroups.html)
