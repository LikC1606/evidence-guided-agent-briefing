# Failure-conditioned prior pilot: pre-call audit

The local materialization gate passed on 2026-10-08. This is a design and
execution audit, not a model result.

| Check | Result |
|---|---:|
| Prospectively frozen tasks | 6 |
| Failure families | shape (2), dtype (1), return contract (2), metric semantics (1) |
| Faulty starters failing independent verifier | 6/6 |
| Gold repairs passing independent verifier | 6/6 |
| Cross-task stale-prior sources | 6/6 |
| Prior contamination flags | 0/6 |
| Planned model calls | 96 (2 models × 4 arms × 6 tasks × 2 rounds) |
| Model calls made during audit | 0 |

The frozen task catalog hash is
`94607a15298340da87c548dfade3e7c2ffd8c021bcaa6da33bb938734d8833d9`.
The manifest records the protocol and builder hashes and a fixed schedule seed
(`20261008`). The complete machine-readable audit is
`artifacts/failure-conditioned-prior-pilot-20261008/local_audit.json`; the
manifest and task catalog are in the same artifact directory.

The next authorized action is model execution under the frozen manifest. It
must stop if a source hash, task, public probe, verifier, or payload template
changes. The pilot will produce evidence only about fixed-budget recovery on
these six executable failure states; it will not be presented as a general
EGAB efficacy estimate.
