# LLM-SRBench MatSci9 Development Package

This package records the clean MatSci9 development-extension gate for the
EGAB-Lite non-affine stress-response prior.

- All three two-round DeepScientist trials completed with valid exact-byte
  method bindings.
- The frozen round-1 rank condition passed only by a negligible numerical
  difference between Literature Prior and Evidence Only.
- Literature Prior improved over Evidence Only in round 2 but lost decisively
  to Native.
- The result is not promoted, and the remaining nine confirmatory tasks remain
  closed.

See `DEVELOPMENT_RESULT.md` for the interpretation and
`DEVELOPMENT_RESULT.json` for the machine-readable record. The prospective
contracts are:

- `docs/llm-srbench-matsci-development-extension-v1.json`
- `docs/llm-srbench-matsci-prior-freeze-v2.json`
- `docs/llm-srbench-matsci9-development-gate-v1.json`
