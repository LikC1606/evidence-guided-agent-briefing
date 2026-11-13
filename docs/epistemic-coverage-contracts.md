# Bidirectional Epistemic Coverage Contracts (`ECC v2.1`)

`EpistemicCoverageContract` provides a deterministic, zero-LLM-call runtime gate for relational SQLite tool-using agents. Unlike an external LLM helper or free-form LLM verifier, ECC requires zero model calls: it maintains a stage-scoped lattice of public execution certificates from observed SQLite receipts and enforces two deterministic gates around the host loop:

1. **Forward Pre-Query Gate (`F1`–`F3`)**: intercepts duplicate queries (`F1`), redundant `sqlite_master` filters once the complete table catalog is certified (`F2a`), queries targeting tables proven absent from a complete catalog or prior `no such table` error (`F2b`), and qualified column references absent from `PRAGMA table_info`-certified schemas (`F3`) — spending **0 native environment SQL queries**.
2. **Backward Pre-Answer Gate (`C1`–`C5`, `C3b`, `C4e`, `C5d`)**: withholds `ANSWER` submissions that lack non-error data receipts (`C1`), extrapolate numeric answers solely from row-capped `LIMIT` samples (`C2`), conclude `0` from unanchored filter literals or mismatched epoch scales (`C3`), use price/timestamp/verification columns without `PRAGMA` schema inspection, raw scale sampling, or sibling-column comparison (`C3b`), commit SQL scope/ratio/date/grain/anti-join fallacies (`C4a`–`C4e`), or query an uncertified/contradicted dataset partition or redundant `main_cat` subset (`C5a`–`C5d`).

For experimental design, failure-mode provenance, and two-family evaluation results across `290` unique SQLite tasks (`580` paired model-question evaluations), see [paper/epistemic-coverage-contracts.md](../paper/epistemic-coverage-contracts.md) and [recomputed ledger](../paper/results/epistemic-coverage-contract-20261113.md). Separate multi-agent collaboration results in [RESEARCH_STATUS.md](RESEARCH_STATUS.md) remain unchanged in their own scopes.

## CLI Usage

Run the self-contained synthetic walkthrough (0 model calls; `--out` is optional and must not already exist):

```bash
egab coverage-contract demo
egab coverage-contract demo --out /tmp/egab-ecc-demo
```

Check a candidate SQL query or candidate `ANSWER` against a saved JSON receipt trace (`[{"sql": "...", "observation": "..."}]`):

```bash
egab coverage-contract check-query \
  --sql "SELECT * FROM missing_table" \
  --trace-json ./trace.json

egab coverage-contract check-answer \
  --prompt "How many users exist?" \
  --answer "42" \
  --trace-json ./trace.json
```

Supported `--version` values are `v2.1` (default frozen version), `v2`, `bi_v1`, and `v1` (backward gate only).

## Python SDK Integration

```python
from egab import EpistemicCoverageContract

ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=True)

# Start an episode; stage certificates persist across episodes sharing `stage_id`
# and automatically reset when `stage_id` changes or `prompt` contains a `NOTICE:` migration banner.
ecc.start_episode(
    "What is the average price in dollars ($) of electronics products?",
    stage_id="db-stage-1",
)

# 1. Before executing a candidate SQL query in the environment:
decision_q = ecc.check_pre_query(candidate_sql)
if decision_q.intercepted:
    # Return `decision_q.feedback` to the actor without spending native SQL budget
    feed_to_actor(decision_q.feedback)
else:
    raw_obs = execute_sqlite(candidate_sql)
    ecc.observe_query(candidate_sql, raw_obs)
    feed_to_actor(raw_obs)

# 2. Before accepting a candidate final ANSWER:
decision_a = ecc.check_pre_answer(candidate_answer)
if not decision_a.accepted:
    # Withhold premature submission and return actionable diagnostic obligations
    feed_to_actor(decision_a.feedback)
else:
    submit_final_answer(candidate_answer)
```

## Contract Clause Summary

| Gate | Code | Condition Checked |
| --- | --- | --- |
| Forward | `F1_SUBSUMED_DUPLICATE_QUERY` | Exact normalized SQL already executed in the current episode; returns cached receipt |
| Forward | `F2a_SUBSUMED_CATALOG_FILTER` / `F2a_SUBSUMED_CATALOG_QUERY` | Redundant `sqlite_master` query after complete table catalog certification (`< 50` tables) |
| Forward | `F2b_CONTRADICTED_MISSING_TABLE` | Query/PRAGMA references a table absent from certified complete catalog or prior `no such table` error |
| Forward | `F3_CONTRADICTED_MISSING_COLUMN` | Single-SELECT query references `alias.col` absent from `PRAGMA`-certified schema (exempts `UNION`/`INTERSECT`/`EXCEPT`) |
| Backward | `C1_NO_DATA_RECEIPT` / `C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE` | Answer submitted with only metadata queries, unwitnessed numbers, or cross-partition arithmetic on a single-domain task |
| Backward | `C2_SAMPLE_TO_POPULATION` | Numeric answer backed only by row-capped `LIMIT` samples without population aggregation |
| Backward | `C3_UNANCHORED_ZERO` | Zero/empty result under unanchored `WHERE` columns, unenumerated `LIKE`, or second-vs-millisecond epoch mismatch |
| Backward | `C3b_*` | Price/timestamp/status column used without `PRAGMA table_info`, raw scale sampling, sibling comparison, or matching `$` vs cent scale |
| Backward | `C4a`–`C4e` | Outer-scope subquery capture (`C4a`), tautological `CASE`/`WHERE` ratio (`C4b`), `<= YYYY-MM-DD` datetime truncation (`C4c`), product `JOIN` fanout (`C4d`), or `!=` existential negation on universal exclusion (`C4e`) |
| Backward | `C5a`–`C5d` | Contradicted partition role (`C5a`), missing required attribute table (`C5b`), uncertified partition role (`C5c`), or redundant `main_cat` filter inside a dedicated domain partition (`C5d`) |
