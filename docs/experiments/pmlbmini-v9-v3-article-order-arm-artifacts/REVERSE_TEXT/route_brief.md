# Experimental Routes

- If training ROC-AUC is perfect without a public inner-dev ROC-AUC gain, stop increasing model complexity.
- A complexity pivot changes only `model_family` to one bounded tree ensemble.
- If the first atomic linear-pipeline probe is neutral or worse, diagnose it and pivot.
- Prefer a candidate only when public inner-dev ROC-AUC improves without increasing the train-dev gap.
- Select candidates by mean inner-dev ROC-AUC; use train-dev gap only as a diagnostic.
- The first candidate changes exactly one regularization or scaler field.
- Start from the frozen L2 logistic-regression baseline.

This prose supplies route context only. It contains no target-dataset outer-test result.
