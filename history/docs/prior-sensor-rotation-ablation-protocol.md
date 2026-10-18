# Frozen-program empirical rotation-column ablation

2026-10-06. This is a computational diagnostic after observing the earlier
N/M outcomes, not a new agent-prior intervention or identification of mediation.
Freeze all choices before executing this diagnostic. The concurrent new
fact/construction campaign has immutable payloads and never consumes these
diagnostic results.

Use all planned DeepSeek N/M revision slots from the completed HAR and
MotionSense cohorts: HAR two draws/regime and MotionSense three draws/regime.
Twenty slots include 18 executable programs and two original failures. Keep
the failures unavailable and do not regenerate/repair/select programs.

For each executable program, compute columns on 96 evenly spaced original
training windows (indices chosen without labels), and two independently
rotated copies. Seeds 614101/614102, proper common xyz rotation per window,
constant in time. A column passes the empirical invariance probe if every
value in both tests is close to its native value at rtol=1e-7, atol=1e-8.
This is a finite numerical property test, not proof of global invariance.
No label, validation score or query outcome determines the column mask.

Fit three original ExtraTrees configurations on the same training data:
full representation, only empirical-invariant columns active, and only
empirical-sensitive columns active. Set inactive columns to zero everywhere;
preserve all original columns/order and max_features=1.0. Classifier refitting
changes split choices. No masked endpoint can be attributed exclusively to
one causal scientific variable or to text treatment.

Full-program development-query predictions must exactly reproduce the saved
original prediction. If they fail identity, retain a verification failure and
do not accept masked comparisons. Require the original static program gate,
1--256 finite columns and small-batch feature identity. Each candidate has
one 240-second wall/210-second CPU/5-GiB attempt for at most three fits.
Use one thread. Keep stage-specific prediction counts and program hashes.

HAR primary diagnostic endpoint is the already scored official test's 2947
windows; MotionSense uses its already scored 921 query windows. Development
query (HAR 460 windows) is used only for full-program identity. Workers contain
training labels and unlabeled query/test signals; query truth is held outside.
All program predictions precede diagnostic scoring. No model requests occur.
Planned computation is 18 times three = 54 fits; never silently add fits.

Report all 20 slots, empirical-invariant/total column counts, all three F1
endpoints and paired N/M gaps with planned/complete coverage. Masks vary per
program. Do not compare unequal available subsets without disclosure, turn
the masks into a material-selection policy, or infer agent knowledge/internal
attention from columns. In particular, better invariant-only prediction is
not evidence that invariant text improves generation.

Audit source/array/program/prediction hashes, finite probes, masks, feature
counts, exact development identity and endpoint/contrast reconstruction without
refitting or executing candidates. This bounded diagnostic may falsify a simple
"more invariant columns explain all gains" story; it cannot prove mediation.
