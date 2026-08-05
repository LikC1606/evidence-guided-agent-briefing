# Endpoint Erratum

The campaign's stored metrics are from the official LLM-SRBench `test` split,
not `ood_test`. A post-run endpoint audit matched each of the six owner-only
`hidden_test.npz` files exactly against the official HDF5 rows after replaying
the frozen permutation. Every file matched `test`; none matched `ood_test`.

The numerical comparisons are unchanged. Literature Prior still beat Native in
12/12 task-framework blocks and Evidence Only in 11/11 estimable blocks on the
official ID test endpoint. This remains useful controlled evidence for a startup
effect, but it does not evaluate the preregistered OOD endpoint. Therefore the
campaign cannot be reported as an OOD confirmatory pass.

The original block and campaign receipts are preserved byte-for-byte. The
machine-readable audit and affected snapshot hashes are in
`ENDPOINT_ERRATUM.json`. The snapshot builder now requires an explicit owner-only
split selection for OOD experiments and has direct API and CLI regression tests.
