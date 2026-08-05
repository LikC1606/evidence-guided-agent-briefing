# LLM-SRBench CRK2 Stability Development Result

This compact package records the frozen CRK2 development-extension gate for
the EGAB-Lite reaction-kinetics stability prior. It is development evidence,
not confirmatory evidence.

- Every arm received the same near-future extrapolation objective and
  controller-enforced support-edge validation design.
- Native saturated CRK2 in round 1 with OOD NMSE `3.9706e-8`.
- Literature Prior used and supported the calibrated stability property, but
  its round-1 OOD NMSE was `1.0929e-5`, worse than Native.
- Evidence Only emitted an AST-equivalent method but failed the frozen
  exact-byte source-binding rule. Its owner score is retained for diagnosis
  only and does not count in the gate.
- The frozen gate failed. The remaining 14 CRK tasks were not opened.

See `DEVELOPMENT_RESULT.md` for the interpretation and
`DEVELOPMENT_RESULT.json` for the machine-readable record. Frozen contracts
are in:

- `docs/llm-srbench-crk-development-extension-v1.json`
- `docs/llm-srbench-crk-stability-prior-freeze-v1.json`
- `docs/llm-srbench-crk2-stability-development-gate-v1.json`
