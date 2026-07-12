import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_evidence_registry.py"


def card_text(evidence_id: str, paper_id: str) -> str:
    return (
        f"paper_id: {paper_id}\n"
        f"evidence_id: {evidence_id}\n"
        "citation: Example 2026\n"
        "question_ids: [q-1]\n"
        "primary_bucket: method\n"
        "secondary_buckets: []\n"
        "question: Does it help?\n"
        "core_finding: It helps in the reported setting.\n"
        "benchmark: demo\n"
        "metric: score\n"
        "route_implication: Test it.\n"
        "failure_implication: Check transfer.\n"
        "claim_implication: Route evidence only.\n"
        "supports_claims: []\n"
        "contradicts_claims: []\n"
        "benchmark_match_level: direct\n"
        "metric_match_level: direct\n"
        "transfer_risk: medium\n"
        "recency_flag: current\n"
        "source_type: primary_paper\n"
        "confidence: medium\n"
        "review_status: accepted\n"
    )


def run_registry(task_root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(task_root)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_registry_emits_canonical_evidence_ids(tmp_path: Path) -> None:
    cards = tmp_path / "evidence_cards"
    cards.mkdir()
    (cards / "card.md").write_text(card_text("E-001", "paper-1"), encoding="utf-8")

    completed = run_registry(tmp_path)

    assert completed.returncode == 0, completed.stderr
    registry = json.loads((tmp_path / "evidence_registry.json").read_text(encoding="utf-8"))
    assert registry[0]["evidence_id"] == "E-001"
    assert registry[0]["paper_id"] == "paper-1"
    assert registry[0]["review_status"] == "accepted"


def test_registry_rejects_duplicate_evidence_ids(tmp_path: Path) -> None:
    cards = tmp_path / "evidence_cards"
    cards.mkdir()
    (cards / "one.md").write_text(card_text("E-001", "paper-1"), encoding="utf-8")
    (cards / "two.md").write_text(card_text("E-001", "paper-2"), encoding="utf-8")

    completed = run_registry(tmp_path)

    assert completed.returncode != 0
    assert "duplicate evidence_id" in completed.stderr
    assert not (tmp_path / "evidence_registry.json").exists()


def test_registry_does_not_promote_draft_cards(tmp_path: Path) -> None:
    cards = tmp_path / "evidence_cards"
    drafts = cards / "drafts"
    drafts.mkdir(parents=True)
    (cards / "retained.md").write_text(card_text("E-001", "paper-1"), encoding="utf-8")
    (drafts / "draft.md").write_text(card_text("E-DRAFT", "paper-draft"), encoding="utf-8")

    completed = run_registry(tmp_path)

    assert completed.returncode == 0, completed.stderr
    registry = json.loads((tmp_path / "evidence_registry.json").read_text(encoding="utf-8"))
    assert [row["evidence_id"] for row in registry] == ["E-001"]
