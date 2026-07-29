# EGAB V14 Interim Results Tables

Source manifest: `docs/egab-v14-paper-results-manifest.json`

## Frozen Public Blocks

All rows compare Literature Prior with matched Uniform Prior under frozen common
random numbers. Candidate delta measures the first generated hypothesis before
fallback; final delta measures the deployed result after public-only selection.

| Domain | Framework | Metric | Cells / pairs | Candidate delta | Final delta | Invalid | Gate |
|---|---|---|---:|---:|---:|---:|---|
| Hill-Valley | AutoResearch | ROC-AUC | 24 / 12 | +0.1301 | +0.0559 | 0 | passed |
| Hill-Valley | DeepScientist | ROC-AUC | 24 / 12 | +0.0873 | +0.0442 | 0 | passed |
| DREAM4 | AutoResearch | AUPRC | 24 / 12 | +0.0843 | +0.0366 | 0 | passed |
| DREAM4 | DeepScientist | AUPRC | 24 / 12 | +0.0683 | +0.0291 | 0 | passed |

Total: `96` cells, `48` paired blocks, `0` invalid candidates. Metrics are not
pooled across domains.

These blocks are frozen development-conditioned mechanism evidence. They are
not the complete prospective efficacy experiment because all headline metrics
are public-only and the benchmark families were reached through prior pilots.

## Mechanism Stratification

The shared random number produces either the same sampled state in both arms or
different sampled states. Same-state pairs are a hash-verified startup placebo;
discordant pairs test whether the source-conditioned probability changes the
first open hypothesis and its endpoint.

| Domain | Framework | Discordant candidate delta | Same-state candidate delta | Difference |
|---|---|---:|---:|---:|
| Hill-Valley | AutoResearch | +0.4279 | +0.0060 | +0.4220 |
| Hill-Valley | DeepScientist | +0.3742 | -0.0323 | +0.4065 |
| DREAM4 | AutoResearch | +0.1927 | +0.0047 | +0.1880 |
| DREAM4 | DeepScientist | +0.1613 | +0.0001 | +0.1612 |

All four weighted candidate effects, weighted final effects, and
discordant-minus-same-state contrasts are positive. All same-state startup hash
placebos pass.

## Hill-Valley Hidden External Validation

All `96` sealed candidate/final artifacts were evaluated once on the disjoint
owner test split with `0` model calls, no hidden feedback, and no retry. Invalid
artifacts use the frozen incumbent hidden score in the primary intention-to-treat
estimate.

| Framework | Endpoint | Public delta | Hidden delta | Hidden - public | W/T/L | Invalid artifacts |
|---|---|---:|---:|---:|---:|---:|
| AutoResearch | candidate | +0.1301 | +0.0756 | -0.0545 | 6/1/5 | 3 Uniform |
| AutoResearch | final | +0.0559 | +0.0752 | +0.0193 | 5/4/3 | 3 Uniform |
| DeepScientist | candidate | +0.0873 | +0.0474 | -0.0399 | 6/1/5 | 2 Literature |
| DeepScientist | final | +0.0442 | +0.0138 | -0.0304 | 5/2/5 | 2 Literature |

The candidate effect retained `58.1%` of its public magnitude in AutoResearch
and `54.3%` in DeepScientist. Both framework-level candidate and final effects
remain positive, so the preregistered no-joint-reversal gate passes. Task-level
effects are heterogeneous: AutoResearch candidate is `-0.0095` on vector-f,
and DeepScientist final is `-0.0117` on vector-e.

This is `post_public_external_validation`, not original confirmatory evidence.
It supports endpoint persistence within Hill-Valley but does not address the
benchmark-selection bias of the existing V14 campaign.

## Native Supplement

These comparisons were frozen after the core outcomes and are supplementary,
not confirmatory.

| Framework | Hill-Valley candidate delta | DREAM4 candidate delta | Cells | Invalid |
|---|---:|---:|---:|---:|
| AutoResearch | +0.2774 | +0.0922 | 24 | 0 |
| DeepScientist | +0.2987 | +0.0930 | 24 | 0 |

## Independent Negative Screen

UCI HAR failed its predeclared pilot gate. In the valid Acc pair, Literature
scored `0.9650` and Uniform scored `0.9722`, for a candidate delta of `-0.0071`.
The Gyro pair was not estimable because the Literature implementation was
invalid and the Uniform cell encountered an audit false positive. No full
AutoResearch block or DeepScientist replication was authorized.

## Claim Boundary

The results support a bounded mechanism claim: source-grounded task-start
probabilities can improve first-hypothesis quality when they change the sampled
predictive state supplied to an open research agent. They do not establish
universal task improvement, cross-domain metric comparability, or
population-level statistical significance. Hill-Valley has a real disjoint
owner test split and passed the no-joint-reversal hidden gate; the V14 DREAM4
builder does not currently provide a same-task hidden endpoint.
