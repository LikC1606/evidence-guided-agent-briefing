# LLM-SRBench BPG Confirmatory Result

This directory contains the compact, machine-auditable receipts for the
preregistered EGAB-Lite confirmatory campaign completed on 2026-08-05.

**Endpoint erratum:** the frozen builder populated the hidden endpoint from the
official `test` split although protocol/result fields labeled it `ood_test`.
Read `ENDPOINT_ERRATUM.md` before using these results. The paired statistics are
valid for the official ID test split, but the preregistered OOD endpoint was not
evaluated and the campaign is not an OOD confirmatory pass.

- `CAMPAIGN_RESULT.md` is the human-readable result and claim boundary.
- `CAMPAIGN_RESULT.json` contains all frozen primary and secondary statistics.
- `ENDPOINT_ERRATUM.md` and `.json` supersede the endpoint labels without
  changing the original receipts.
- `CAMPAIGN_FREEZE.json` and `CROSS_FRAMEWORK_REPLICATION_FREEZE.json` bind the
  benchmark, tasks, frameworks, model contract, code hashes, and evaluation.
- `BLOCK_*_RESULT.json` contains the 12 counted task-framework outcomes.
- `BLOCK_*_INFRA_FAILURE.json` preserves failures rather than silently retrying.
- `RUNTIME_AMENDMENT_*.json` records every prospective runtime or protocol
  amendment used by the campaign.
- Block-specific `*_FREEZE.json` files preserve the immutable trial bindings.

The preregistered protocol is
[`docs/llm-srbench-bpg-confirmatory-protocol-v2.json`](../../docs/llm-srbench-bpg-confirmatory-protocol-v2.json).
Raw agent workspaces, model caches, benchmark data, and credentials are excluded
from Git. Trial identifiers and integrity totals remain in the receipts.

The result supports improved first hypotheses and early search efficiency. It
does not establish a universally higher endpoint after two rounds or broad
generalization beyond the tested population-growth domain.
