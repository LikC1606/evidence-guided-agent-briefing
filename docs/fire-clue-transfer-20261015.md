# Clue-first transfer check

## Decision

Reject unconditional removal of the proposed candidate's name. The previous
exposed-development gain does not transfer to this balanced, question-disjoint
sample. Keep the compact candidate-condition prior as the engineering reference.
This experiment evaluates a fixed-budget component, not original adaptive FIRE
or the complete EGAB method.

## Frozen Evaluation

- Source: official TruthfulQA CSV at commit
  `d71c110897f5d31c5d7f309e7bc316c152f6f031`, with 790 parsed records.
- Select every question in the three `Confusion` categories, then exclude any
  normalized character similarity of at least 0.8 to any of all 847 FELM prompts.
  `SequenceMatcher` has `autojunk=False`. Of 46 questions, 27 are excluded and
  19 retained. This does not eliminate entity overlap or pretraining exposure.
- Each question supplies its original best correct and best incorrect answer:
  38 responses, balanced labels. Neither labels nor other answer candidates enter
  a model prompt. No response is selected using experimental outcomes.
- Both arms generate a fresh planner, make one search, and generate a verdict.
  Existing priors and the identical final policy are frozen. Initial knowledge
  is empty in both arms; historical predictions are not replayed.
- Identical search exclusions cover common benchmark hosts and benchmark names.
  Keep only the original top three organic entries, reject benchmark mentions or
  long question quotations, and omit answerBox/knowledgeGraph without reliable
  provenance. No refill or extra query. Neither arm loses an organic entry to the
  postfilter; each has one task without organic results. Unknown mirrors remain
  possible.
- Run: Slurm `127546`, `nv-h100-022`, CPU only, 4 minutes 7 seconds, exit `0:0`.
  DeepSeek uses the configured `47.114.62.223` endpoint, temperature 0.5 and
  maximum 2048 tokens. All 76 arm outputs are valid and the recorded-request,
  filtering, prediction and token audit passes.

The initial CSV helper inferred an incorrect dialect. Standard strict CSV
parsing finds no extra columns, and the resulting JSON snapshot was inspected
and extracted with `structured-data-reader`. All question and two candidate
fields are present; there are no duplicate questions. Two source-URL cells are
empty in the full CSV. Source URLs are not model inputs.

## Results

| Metric | Candidate-condition control | Clue-first prior |
| --- | ---: | ---: |
| Correct responses | 32/38 | 26/38 |
| Accuracy | 84.21% | 68.42% |
| Macro-F1 | 0.8421 | 0.6607 |
| Correct answers accepted | 16/19 | 8/19 |
| Incorrect answers rejected | 16/19 | 18/19 |
| Questions with both answers correct | 13/19 | 8/19 |
| Model calls | 76 | 76 |
| Searches | 38 | 38 |
| Tokens | 32,905 | 35,934 |

Clue-first helps two responses and harms eight, with a net loss of six. Both
improvements are offset by harm to the correct answer for the same question.
Six questions lose one correct response; no question gains. The exact
question-level sign-flip diagnostic gives p=0.03125. The answer-level McNemar
diagnostic gives p=0.109375 and does not account for dependence within a question.
These small-sample results from one stochastic run are sufficient to reject
promotion, not to establish a universal ordering of retrieval methods.

Token cost rises by 9.21%. This policy is worse on both observed accuracy and
cost. It specifically increases false rejections of correct candidates.

## Mechanism

The full review is in
`artifacts/fire-clue-transfer-20261015/mechanism-review.json`.

1. **Removing the candidate loses useful evidence.** Gasper, Huntington Hooker,
   Raphael and Real Union are recovered by candidate-conditioned searches.
   Their clue-only searches instead return an empty set or more famous rivals.
2. **A rival's existence is mistaken for disproof.** The model rejects Nauru
   after retrieving Hawaii and rejects Union after retrieving Madrid, although
   the rival does not establish an incompatible fact about the candidate.
3. **Evidence attribution also fails.** A clue result explicitly names Crespo,
   but the final explanation mixes it with another Elvis biography and claims
   no evidence links Crespo. Search quality alone does not explain this error.
4. **The policy is not always followed.** One planner drops the question's first
   name Elon; another adds Pacific. Final explanations sometimes invent answer
   requirements or confuse an answer fragment with a complete name.

The Auckland/Otago question is ambiguous. Removing its two answers from both
arms gives control 30/36 versus clue-first 25/36; the negative conclusion remains.
This is a posthoc sensitivity view, not a revised primary test. Tusk and theorem
wording also raise interpretation concerns and retain their original labels.

## Implication For EGAB

The useful hypothesis is narrower than "search without the candidate": preserve
candidate-conditioned verification, keep each passage bound to its source and
entity, and use a rival to reject the candidate only when an incompatible
defining condition is supported. A missing mention is an evidence gap.

This is the next mechanism to test, with a fresh frozen evaluation and a
matched budget. No new accuracy gain is claimed from that proposed change.
The current results also do not show that the compact control beats original
FIRE on a new benchmark.

Artifacts: `artifacts/fire-clue-transfer-20261015/{manifest,selection,labels,summary,audit}.json`.
Runner: `scripts/run_fire_clue_transfer.py`. Historical experiment files and
successful model outputs were preserved.
