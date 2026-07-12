import json
from pathlib import Path

from scripts.check_task_prior_readiness import assess_task_prior_readiness


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def package(tmp_path: Path) -> Path:
    root = tmp_path / "package"
    write_json(
        root / "task_contract.json",
        {"contract_version": "egab.task_prior_task_contract.v1"},
    )
    write_json(
        root / "evidence.json",
        {
            "contract_version": "egab.task_prior_evidence.v1",
            "sources": [{"source_id": "S001", "status": "retained", "sha256": "a" * 64}],
            "evidence": [
                {
                    "evidence_id": "E001",
                    "source_id": "S001",
                    "task_relation": "Direct task match",
                    "review_status": "accepted",
                }
            ],
        },
    )
    write_json(
        root / "sources" / "S001" / "source.json",
        {"source_id": "S001", "status": "retained", "bucket": "implementation"},
    )
    write_json(
        root / "prior.json",
        {
            "contract_version": "egab.soft_prior.v1",
            "routes": [
                {"route_id": "R1", "role": "baseline", "priority": 1},
                {"route_id": "R2", "role": "candidate", "priority": 2},
            ],
        },
    )
    return root


def policy() -> dict[str, object]:
    return {
        "contract_version": "egab.task_prior_readiness_policy.v1",
        "minimum_retained_sources": 1,
        "required_source_roles": ["implementation"],
        "allowed_route_capabilities": ["declared_api"],
        "route_capabilities": {"R2": ["declared_api"]},
        "baseline_preverified": True,
    }


def test_ready_package_selects_first_feasible_nonbaseline_route(tmp_path: Path) -> None:
    report = assess_task_prior_readiness(package(tmp_path), policy())

    assert report["status"] == "ready"
    assert report["first_action_route_id"] == "R2"
    assert report["retained_source_count"] == 1
    assert report["task_relevant_retained_source_count"] == 1
    assert report["violation_codes"] == []


def test_gate_reports_source_and_route_capability_failures(tmp_path: Path) -> None:
    root = package(tmp_path)
    broken = policy()
    broken["minimum_retained_sources"] = 2
    broken["required_source_roles"] = ["implementation", "failure"]
    broken["route_capabilities"] = {"R2": ["unsupported_api"]}

    report = assess_task_prior_readiness(root, broken)

    assert report["status"] == "not_ready"
    assert report["violation_codes"] == [
        "insufficient_retained_sources",
        "missing_required_source_roles",
        "unsupported_route_capability",
        "no_feasible_actionable_route",
    ]


def test_gate_rejects_active_route_without_capability_declaration(tmp_path: Path) -> None:
    broken = policy()
    broken["route_capabilities"] = {}

    report = assess_task_prior_readiness(package(tmp_path), broken)

    assert report["status"] == "not_ready"
    assert report["violation_codes"] == ["missing_route_capabilities", "no_feasible_actionable_route"]
