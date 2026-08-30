import hashlib

from scripts.summarize_pmlbmini_article_order_matrix import (
    compare,
    reported_artifact_names,
    sha256_file,
)


def test_compare_uses_a_small_numeric_tolerance() -> None:
    assert compare(0.8, 0.7) == "win"
    assert compare(0.7, 0.8) == "loss"
    assert compare(0.7, 0.7 + 1e-13) == "tie"


def test_sha256_file(tmp_path) -> None:
    path = tmp_path / "record.json"
    content = b'{"status":"ok"}\n'
    path.write_bytes(content)
    assert sha256_file(path) == hashlib.sha256(content).hexdigest()


def test_reported_artifact_names_supports_artifact_and_path_fields() -> None:
    outcome = {
        "artifact_use": {
            "agent_reported_trace": [
                {"artifact": "article.txt"},
                {"path": "egab_input/policy_ir.json"},
            ]
        }
    }
    assert reported_artifact_names(outcome) == {"article.txt", "policy_ir.json"}
