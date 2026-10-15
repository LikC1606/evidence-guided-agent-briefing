# Execution-environment correction

Date: 2026-10-05; identified during the first corrected-endpoint block.

The target contract permits equivalent pure Python algorithms and forbids file,
network, subprocess and introspection access. The frozen executor additionally
omitted harmless standard builtins, including hash, type, filter and KeyError,
without stating those omissions in the task interface. A no-source GLM program
used hash for a legitimate independent-unit dictionary and failed with
NameError. That failure is an evaluator implementation error, not evidence
about material effectiveness.

The original executor, scoring records, prompts and API outputs remain fixed.
A separate executor restores ordinary pure builtins and exception classes.
It preserves imports, introspection restrictions, references, tolerance,
partition rules, resource limits, checks and output classification. No model
is recalled, no target is replaced, and no result-dependent threshold changes.
All available programs from all arms receive the same corrected evaluation.
Length/transport-invalid cells keep their original failure status and budget.

Corrected scores are stored separately, linked by cell ID, raw-output hash,
legacy-score hash and executor hash. Reports must distinguish legacy and
corrected results and identify every score change. Corrected contract-compliant
evaluation is the scientifically interpretable endpoint; the exact frozen
legacy endpoint remains available as an implementation diagnostic. This is
an explicit post-freeze implementation correction, not an unmodified
preregistered analysis. A future held-out cohort must freeze the corrected
executor and independently authored pure-Python execution fixtures first.
