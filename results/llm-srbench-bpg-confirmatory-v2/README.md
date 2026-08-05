# LLM-SRBench BPG Confirmatory Result

This directory contains the compact, machine-auditable receipts for the
preregistered EGAB-Lite confirmatory campaign completed on 2026-08-05.

- `CAMPAIGN_RESULT.md` is the human-readable result and claim boundary.
- `CAMPAIGN_RESULT.json` contains all frozen primary and secondary statistics.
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
