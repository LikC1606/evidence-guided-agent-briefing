#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
from collections import deque
from pathlib import Path

from workflow_dag_lib import artifact_specs, consumer_map, step_specs, topological_step_order


ROOT = Path(os.environ.get("EGAB_ROOT", Path(__file__).resolve().parents[1])).resolve()
SKILL_SCRIPTS = Path(os.environ.get("EGAB_SCRIPT_DIR", ROOT / "scripts")).resolve()


def resolve_artifact_id(task_root: Path, artifact_ref: str, artifacts: dict[str, dict[str, object]]) -> str:
    ref_path = Path(artifact_ref)
    normalized = str((task_root / ref_path).resolve()) if not ref_path.is_absolute() else str(ref_path.resolve())
    matches = []
    for artifact_id, spec in artifacts.items():
        candidate = Path(spec["path"]).resolve()
        if artifact_ref == artifact_id or ref_path.name == candidate.name or normalized == str(candidate):
            matches.append(artifact_id)
    if not matches:
        raise SystemExit(f"Unknown artifact reference: {artifact_ref}")
    if len(matches) > 1 and artifact_ref not in matches:
        raise SystemExit(f"Ambiguous artifact reference: {artifact_ref} -> {matches}")
    return artifact_ref if artifact_ref in matches else matches[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="Plan deterministic rebuild from one changed artifact.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("artifact")
    args = parser.parse_args()

    task_root = args.task_root.resolve()
    artifacts = artifact_specs(task_root)
    steps = step_specs(SKILL_SCRIPTS)
    step_lookup = {str(step["step_id"]): step for step in steps}
    consumers = consumer_map(steps)
    step_order = topological_step_order(steps, artifacts)

    changed_artifact_id = resolve_artifact_id(task_root, args.artifact, artifacts)
    affected_artifacts = {changed_artifact_id}
    affected_steps: set[str] = set()
    queue = deque([changed_artifact_id])
    while queue:
        artifact_id = queue.popleft()
        for step_id in consumers.get(artifact_id, []):
            if step_id not in affected_steps:
                affected_steps.add(step_id)
                for produced_artifact_id in step_lookup[step_id].get("produces", []):
                    produced_artifact_id = str(produced_artifact_id)
                    if produced_artifact_id not in affected_artifacts:
                        affected_artifacts.add(produced_artifact_id)
                        queue.append(produced_artifact_id)

    rebuild_steps = [step_id for step_id in step_order if step_id in affected_steps]
    payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "changed_artifact": {
            "artifact_id": changed_artifact_id,
            "path": str(artifacts[changed_artifact_id]["path"]),
        },
        "affected_artifacts": [
            {
                "artifact_id": artifact_id,
                "path": str(artifacts[artifact_id]["path"]),
                "producer": artifacts[artifact_id]["producer"],
            }
            for artifact_id in sorted(affected_artifacts)
        ],
        "rebuild_steps": [
            {
                "step_id": step_id,
                "script": str(step_lookup[step_id]["script"]),
                "optional": bool(step_lookup[step_id]["optional"]),
            }
            for step_id in rebuild_steps
        ],
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
