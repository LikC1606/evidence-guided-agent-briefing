import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POLICY_SOURCE = ROOT / "benchmarks" / "external_symbolic_policy" / "policy_source"
PRODUCTION_CATALOG = ROOT / "benchmarks" / "external_symbolic_policy" / "source_catalog.json"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def all_policy_text() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(POLICY_SOURCE.rglob("*"))
        if path.is_file()
    )


def test_symbolic_policy_uses_primary_non_lm_evidence() -> None:
    registry = read_json(POLICY_SOURCE / "evidence_registry.json")
    ids = {row["evidence_id"] for row in registry}

    assert {"E_AIF_2019", "E_SINDY_2016", "E_SRBENCH_2021"} <= ids
    assert all(row["source_url"].startswith(("https://arxiv.org/", "https://doi.org/")) for row in registry)
    assert all(row["evidence_type"] == "primary_paper" for row in registry)


def test_policy_contains_diagnostic_family_routes_and_public_feedback_pivots() -> None:
    policy = read_json(POLICY_SOURCE / "policy_ir.json")
    route_text = json.dumps(
        {"routes": policy["route_clusters"], "pivots": policy["pivot_rules"]},
        ensure_ascii=False,
    ).lower()

    for term in ["polynomial", "ratio", "trigonometric", "separable", "public validation"]:
        assert term in route_text


def test_free_text_and_verified_arms_match_evidence_and_tokens() -> None:
    free = read_json(POLICY_SOURCE / "arm_artifacts" / "FREE_TEXT_BRIEF" / "mount_manifest.json")
    verified = read_json(
        POLICY_SOURCE / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json"
    )

    assert free["evidence_fingerprint"] == verified["evidence_fingerprint"]
    assert free["token_count"] > 0 and verified["token_count"] > 0
    assert abs(free["token_count"] - verified["token_count"]) / verified["token_count"] <= 0.05


def test_policy_source_contains_no_selected_equation_or_dataset_identity() -> None:
    text = all_policy_text().lower()
    catalog = read_json(PRODUCTION_CATALOG)

    for row in catalog["problems"]:
        assert row["source"]["dataset_name"].lower() not in text
        assert row["equation"]["canonical"].lower() not in text
