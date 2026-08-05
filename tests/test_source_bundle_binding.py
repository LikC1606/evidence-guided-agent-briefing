from __future__ import annotations

import copy
from pathlib import Path

from scripts.source_bundle_binding import (
    freeze_source_bundle,
    source_tree_sha256,
    validate_source_bundle_binding,
)


def _sources(root: Path) -> Path:
    source = root / "sources"
    (source / "S001").mkdir(parents=True)
    (source / "S001" / "parsed.md").write_text("frozen evidence\n", encoding="utf-8")
    (source / "S001" / "source.json").write_text("{}\n", encoding="utf-8")
    return source


def test_source_bundle_is_content_addressed_and_reused(tmp_path: Path) -> None:
    source = _sources(tmp_path / "package")
    kwargs = {
        "source_root": source,
        "bundle_store_root": tmp_path / "source_bundles",
        "evidence_snapshot_sha256": "a" * 64,
        "evidence_store_sha256": "b" * 64,
    }

    first, first_root = freeze_source_bundle(**kwargs)
    second, second_root = freeze_source_bundle(**kwargs)

    assert first == second
    assert first_root == second_root
    assert first_root.name == source_tree_sha256(source)
    assert len([path for path in (tmp_path / "source_bundles").iterdir()]) == 1
    assert validate_source_bundle_binding(first, bundle_root=first_root) == []


def test_source_bundle_validation_detects_content_changes(tmp_path: Path) -> None:
    source = _sources(tmp_path / "package")
    binding, bundle = freeze_source_bundle(
        source_root=source,
        bundle_store_root=tmp_path / "source_bundles",
        evidence_snapshot_sha256="a" * 64,
        evidence_store_sha256="b" * 64,
    )
    (bundle / "S001" / "parsed.md").write_text("changed\n", encoding="utf-8")

    assert "source bundle content does not match the binding" in (
        validate_source_bundle_binding(binding, bundle_root=bundle)
    )


def test_source_bundle_validation_rejects_windows_and_parent_paths(tmp_path: Path) -> None:
    source = _sources(tmp_path / "package")
    binding, _ = freeze_source_bundle(
        source_root=source,
        bundle_store_root=tmp_path / "source_bundles",
        evidence_snapshot_sha256="a" * 64,
        evidence_store_sha256="b" * 64,
    )
    for unsafe in ("C:/outside.txt", "../outside.txt", "dir\\outside.txt"):
        tampered = copy.deepcopy(binding)
        tampered["files"][0]["path"] = unsafe

        assert "source bundle file path is unsafe" in validate_source_bundle_binding(
            tampered
        )
