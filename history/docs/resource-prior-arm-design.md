# EGAB Resource Prior Arm

## Purpose

`EGAB_RESOURCE_PRIOR` is a stronger startup prior than brief-only EGAB. It gives the downstream agent a frozen local resource bundle before the first autonomous action:

- compact agent brief
- verified policy IR
- searchable local resource index
- read-only query helper
- extracted contract facts
- downstream startup and round-loop playbook
- provenance, hash, and contamination manifests

It is a separate treatment arm. It must not replace or mutate existing `brief-only` runs.

## Arm Boundary

Allowed:

- Build the package before downstream execution.
- Index public papers, public benchmark documentation, official docs, GitHub READMEs/issues, task-visible files, parsed local documents, evidence cards, and reviewed policy artifacts.
- Let the downstream agent query the frozen local index at runtime.

Forbidden:

- Hidden labels or evaluator answer material.
- Target locks.
- Sibling quest outputs.
- Same-comparison `NO_BRIEF` trajectory, endpoint score, or debug logs.
- Runtime EGAB calls, web refresh, or database refresh inside the same run.
- Post-run results used to recompile the package for the same comparison.

## Package Layout

`egab.py resource-prior-package <task_root> --overwrite` writes:

```text
resource_prior/
  EGAB_AGENT_BRIEF.md
  policy_ir.json
  resource_manifest.json
  resource_index.jsonl
  resource_index.sqlite
  query_resource_index.py
  RESOURCE_PRIOR_GUIDE.md
  allowed_resource_contract.md
  contamination_precheck.json
  resource_prior_download_manifest.json
  resource_prior_facts.json
  resource_prior_facts.md
  resource_prior_playbook.json
  resource_prior_playbook.md
  execution_contracts.json
  artifact_hashes.json
```

Before building the package, source requirements can be resolved and explicit public/local resources can be collected with:

```bash
python egab.py resolve-resource-prior-sources <task_root> --overwrite

python egab.py collect-resource-prior-sources <task_root> \
  --spec <task_root>/resource_prior_sources.json \
  --overwrite

python egab.py extract-resource-prior-facts <task_root> --overwrite

python egab.py resource-prior-package <task_root> --overwrite
```

`resource-prior-package` automatically runs fact extraction when `resource_prior_facts.json` / `.md` are absent. Running `extract-resource-prior-facts` explicitly is still useful when reviewing EGAB quality before launch.

The source spec is intentionally explicit:

```json
{
  "sources": [
    {
      "kind": "url",
      "source_id": "benchmark-paper",
      "url": "https://example.org/benchmark.pdf",
      "role": "benchmark_public_doc",
      "allowed_use": "pre-run benchmark and metric understanding"
    },
    {
      "kind": "local_path",
      "source_id": "public-baseline-db",
      "path": "public_assets/baseline.sqlite",
      "role": "public_database",
      "allowed_use": "pre-run implementation planning"
    }
  ]
}
```

Collected files are stored under `source_docs/resource_prior/`, and provenance is written to `resource_prior_download_manifest.json`.

The mounted downstream mode is:

```bash
python egab.py materialize-downstream-package <package_root> \
  --source-task-root <task_root> \
  --mode resource-prior \
  --overwrite-mounted-artifacts
```

## Query Surface

The downstream agent can use:

```bash
cat resource_prior_playbook.md
python query_resource_index.py stats
python query_resource_index.py routes
python query_resource_index.py failures
python query_resource_index.py sources
python query_resource_index.py facts
python query_resource_index.py facts --type output_contract
python query_resource_index.py facts --requirement-id src_benchmark_contract
python query_resource_index.py search "baseline metric"
```

The query helper reads only `resource_index.sqlite` in the frozen package.

## Quality Gate

Before launching `EGAB_RESOURCE_PRIOR`, run:

```bash
python egab.py evaluate-resource-prior-quality <task_root> \
  --require-downloaded-source \
  --output <task_root>/resource_prior_quality_report.json
```

The gate checks:

- required package files exist
- `resource_manifest.json` declares `pre_run_only=true`
- runtime refresh and dynamic EGAB calls are disabled
- artifact hashes match current files
- contamination precheck passed
- SQLite index is queryable
- query helper returns valid JSON
- task contract, route policy, evidence/source records, and claim boundaries exist
- extracted facts have the expected contract and frozen pre-run boundary
- source facts are indexed and required source requirements are covered by source-content facts, not only by `policy_ir.json` metadata
- resource-prior playbook exists, is frozen, and is indexed for startup/round-loop use
- declared metric and output contracts are represented as queryable facts
- explicit collected sources are present when `--require-downloaded-source` is set

The report is a pre-run readiness check. It is not endpoint evidence.

## Experimental Role

Recommended comparison:

| Arm | Visible EGAB artifacts | Role |
|---|---|---|
| `NO_BRIEF` | none | cold-start baseline |
| `EGAB_BRIEF_ONLY` | `EGAB_AGENT_BRIEF.md` only | weak prior |
| `EGAB_RESOURCE_PRIOR` | brief + policy + frozen resource DB + query helper | strong prior |

The endpoint claim must distinguish this from brief-only EGAB. A win by `EGAB_RESOURCE_PRIOR` is evidence that a frozen evidence/resource environment helps downstream search; it is not evidence that a single brief is sufficient.

## Current Implementation Scope

The first implementation builds the resource index from existing EGAB task artifacts:

- `task_context.json`
- `agent_brief.md`
- `policy_ir.json`
- `evidence_registry.json`
- `retrieval/raw_results.jsonl`
- `retrieval/nonpaper_sources/nonpaper_sources.json`
- `source_docs/`
- `parsed_docs/`
- `resource_prior_download_manifest.json`
- `resource_prior_facts.json`

Downloader plugins can be added later, but they must write into the same package contract, extract auditable facts, and freeze before downstream execution.
