# Paper consistency audit

Historical Stage-4 through Stage-8 audit. For the current compact manuscript,
use `paper_evidence_manifest.json` and `submission_readiness_audit.md`.

This targeted audit compares the current paper with the Stage-4 through Stage-8
analysis reports, summary CSV files, and the claim ledger. It checks reported
counts, denominators, contrast direction, and the boundary between endpoint
diagnostics and mechanism claims. Raw records were not changed and no model or
evaluator calls were made.

## Findings

- Stage-4 first-round and round-3 counts, parser-replay counts, mechanism-audit
  counts, and identical-input discordance counts agree with their source
  reports. The first-round replay values (for example, 23/48 to 30/48) and the
  mechanism-audit task-level budget values (for example, 4 rescued tasks) use
  different endpoints and are both retained with their respective labels.
- Stage-5 placement counts agree for original, normalized, XML, and length
  outcomes. The paper describes placement as a joint delimiter-context and
  recency intervention.
- Stage-6 framing counts agree for matched and mismatched material. The paper
  does not infer route choice, anchoring, or harmful obedience from these
  endpoint contrasts.
- Stage-7 recovery denominators and the normalized-scoring correction agree
  with `stage7_recovery_summary.csv` and `stage7_recovery_audit.md`.
- Stage-8 arm counts, marker-retention bounds, and the 48-cell public-probe
  concordance agree with the Stage-8 reports and audit matrix. The paper uses
  `defeasible-versus-authoritative` for the +2/4 public difference, matching
  the sign and the stated favored arm.
- The claim ledger's Stage-8 entry describes concordance as a local scoring
  alignment audit rather than independent validation.

## Validation

- `python -m py_compile paper/analysis/audit_stage8_public_probes.py`
- `git diff --check`
- Stage-8 audit manifest hashes were inspected; the recorded matrix and report
  hashes match the files used for this audit.
