#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from workflow_dag_lib import artifact_specs, consumer_map, step_specs, topological_step_order


ROOT = Path(os.environ.get("EGAB_ROOT", Path(__file__).resolve().parents[1])).resolve()
SKILL_SCRIPTS = Path(os.environ.get("EGAB_SCRIPT_DIR", ROOT / "scripts")).resolve()


def exists_for(path: Path, kind: str) -> bool:
    return path.is_dir() if kind == "directory" else path.is_file()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build workflow DAG and artifact lineage.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root.resolve()
    artifacts = artifact_specs(task_root)
    steps = step_specs(SKILL_SCRIPTS)
    order = topological_step_order(steps, artifacts)
    consumers = consumer_map(steps)

    workflow_payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "source_mode": "v2.1",
        "topological_step_order": order,
        "steps": [
            {
                "step_id": step["step_id"],
                "script": str(step["script"]),
                "consumes": step["consumes"],
                "produces": step["produces"],
                "optional": step["optional"],
                "stage": step["stage"],
            }
            for step in steps
        ],
    }
    lineage_payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "artifacts": {
            artifact_id: {
                "path": str(spec["path"]),
                "kind": spec["kind"],
                "exists": exists_for(Path(spec["path"]), str(spec["kind"])),
                "producer": spec["producer"],
                "consumers": consumers.get(artifact_id, []),
            }
            for artifact_id, spec in artifacts.items()
        },
    }

    (task_root / "workflow_dag.json").write_text(json.dumps(workflow_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (task_root / "artifact_lineage.json").write_text(json.dumps(lineage_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {task_root / 'workflow_dag.json'}")
    print(f"Wrote: {task_root / 'artifact_lineage.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

