#!/usr/bin/env python3
"""Freeze PriorBench v1 task selection before any target-agent call."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.priorbench_v1_selection.v1"
AEON_COMMIT = "6dbe712adc3fc105a0e95d31803d24aab42a3af4"
AEON_SOURCE_PATH = "aeon/datasets/tsc_datasets.py"
AEON_SOURCE_SHA256 = "5d08ac360afd515a57acd7ebb5ba5ab660325e2f3888dd4cdeeae02e8ad29a85"
PMLB_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
PMLB_REPOSITORY_URL = "https://github.com/EpistasisLab/pmlb"
PMLB_PAPER_URL = "https://doi.org/10.1186/s13040-017-0154-4"
SKTIME_DATASETS_COMMIT = "12d0529338a566a8b05a5dcb02f369275d1669b0"
SKTIME_DATASETS_URL = "https://github.com/sktime/sktime-datasets"

UCR_REFERENCE_DATASETS = frozenset(
    {
        "GunPoint",
        "ECG200",
        "ItalyPowerDemand",
        "TwoLeadECG",
        "SonyAIBORobotSurface1",
        "BeetleFly",
        "Wafer",
        "MoteStrain",
    }
)

UCR_SELECTION_COUNT = 3
PMLB_SELECTION_COUNT = 3
UCR_PUBLIC_FRACTION = 0.25
UCR_MAX_ARCHIVE_BYTES = 32 * 1024 * 1024
UCR_MAX_TOTAL_ROWS = 5_000
UCR_MAX_SERIES_LENGTH = 1_024
UCR_MAX_TOTAL_CELLS = 1_500_000
UCR_MIN_TRAIN_ROWS = 20
UCR_MIN_TEST_ROWS = 20
UCR_MIN_CLASS_ROWS = 2

PMLB_MAX_FEATURES = 16
PMLB_GENERATED_SPLIT_ROWS = {"train": 512, "public": 256, "hidden": 512}
PMLB_DECLARED_SOURCE_SHA256 = {
    "corral": "175c5bf22679acece507605c0269159c2104ffe9ddcb68119ec8c8baf3010de3",
    "mux6": "5489616c6233c73567bbf7188ed54ef3e1f31653a3582eafc682f4a9f8e74bdf",
    "parity5": "54388a6fba767cc75f6fd07a0e20339fe9fa3eb4ce9fca3e621f26b00b426d74",
}


def _sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _sha256_path(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _selection_key(
    family: str,
    name: str,
    source_commit: str,
    *,
    namespace: str = "priorbench-v1",
) -> str:
    text = f"{namespace}|{family}|{name}|{source_commit}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _fixed_seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") & 0x7FFFFFFF


def _git_blob(repository: Path, commit: str, relative_path: str) -> bytes:
    repo = repository.expanduser().resolve()
    result = subprocess.run(
        ["git", "cat-file", "blob", f"{commit}:{relative_path}"],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        error = result.stderr.decode("utf-8", errors="replace").strip()
        raise ValueError(f"cannot read frozen git blob {relative_path}: {error}")
    return result.stdout


def _git_lfs_pointer(
    repository: Path, commit: str, relative_path: str
) -> dict[str, Any]:
    pointer = _git_blob(repository, commit, relative_path).decode("utf-8")
    fields: dict[str, str] = {}
    for line in pointer.splitlines():
        key, separator, value = line.partition(" ")
        if separator:
            fields[key] = value.strip()
    oid = fields.get("oid", "")
    size_text = fields.get("size", "")
    if not oid.startswith("sha256:") or not size_text.isdigit():
        raise ValueError(f"invalid Git LFS pointer: {relative_path}")
    return {
        "oid_sha256": oid.removeprefix("sha256:"),
        "size": int(size_text),
        "relative_path": relative_path,
    }


def _git_lfs_worktree_blob(
    repository: Path, commit: str, relative_path: str
) -> bytes:
    """Read an LFS object while binding it to the pointer in the frozen commit."""
    metadata = _git_lfs_pointer(repository, commit, relative_path)
    path = repository.expanduser().resolve() / Path(relative_path)
    content = path.read_bytes()
    if (
        _sha256_bytes(content) != metadata["oid_sha256"]
        or len(content) != metadata["size"]
    ):
        raise ValueError(f"Git LFS worktree object does not match commit: {relative_path}")
    return content


def _git_lfs_object(repository: Path, commit: str, relative_path: str) -> tuple[bytes, dict[str, Any]]:
    """Fetch and read one frozen LFS object without checking out the repository."""
    repo = repository.expanduser().resolve()
    metadata = _git_lfs_pointer(repo, commit, relative_path)
    git_dir_result = subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        text=True,
    )
    if git_dir_result.returncode != 0:
        raise ValueError(f"cannot resolve Git directory for {repo}")
    git_dir = Path(git_dir_result.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = repo / git_dir
    oid = str(metadata["oid_sha256"])
    object_path = git_dir / "lfs" / "objects" / oid[:2] / oid[2:4] / oid
    if not object_path.exists():
        fetch = subprocess.run(
            [
                "git",
                "lfs",
                "fetch",
                f"--include={relative_path}",
                "--exclude=",
                "origin",
                commit,
            ],
            cwd=repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            text=True,
        )
        if fetch.returncode != 0:
            error = fetch.stderr.strip() or fetch.stdout.strip()
            raise RuntimeError(f"Git LFS fetch failed for {relative_path}: {error}")
    content = object_path.read_bytes()
    if _sha256_bytes(content) != oid or len(content) != int(metadata["size"]):
        raise ValueError(f"Git LFS object hash mismatch: {relative_path}")
    return content, metadata


def parse_aeon_catalog(source: bytes) -> list[tuple[str, int]]:
    """Parse the two frozen Aeon catalog assignments without importing Aeon."""
    tree = ast.parse(source.decode("utf-8"), filename=AEON_SOURCE_PATH)
    values: dict[str, object] = {}
    wanted = {"univariate_equal_length", "tsc_zenodo"}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in wanted:
                values[target.id] = ast.literal_eval(node.value)
    names = values.get("univariate_equal_length")
    records = values.get("tsc_zenodo")
    if not isinstance(names, list) or not all(isinstance(name, str) for name in names):
        raise ValueError("Aeon univariate_equal_length list is missing or invalid")
    if not isinstance(records, dict):
        raise ValueError("Aeon tsc_zenodo mapping is missing or invalid")
    catalog: list[tuple[str, int]] = []
    for name in names:
        record_id = records.get(name)
        if not isinstance(record_id, int):
            raise ValueError(f"Aeon Zenodo record is missing for {name}")
        catalog.append((name, record_id))
    return catalog


def _load_ts(content: bytes, *, source_name: str) -> tuple[np.ndarray, list[str], dict[str, str]]:
    metadata: dict[str, str] = {}
    rows: list[list[float]] = []
    labels: list[str] = []
    in_data = False
    text = content.decode("utf-8-sig")
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not in_data:
            if line.lower() == "@data":
                in_data = True
                continue
            if line.startswith("@"):
                key, _, value = line[1:].partition(" ")
                metadata[key.lower()] = value.strip()
            continue
        values_text, separator, label = line.rpartition(":")
        if not separator or not label.strip():
            raise ValueError(f"invalid UEA row in {source_name}")
        if "?" in values_text:
            raise ValueError(f"missing values in {source_name}")
        rows.append([float(value) for value in values_text.split(",")])
        labels.append(label.strip())
    if not in_data or not rows:
        raise ValueError(f"empty UEA data in {source_name}")
    if len(set(map(len, rows))) != 1:
        raise ValueError(f"unequal-length UEA rows in {source_name}")
    if metadata.get("timestamps", "false").lower() != "false":
        raise ValueError(f"timestamped UEA rows in {source_name}")
    if metadata.get("univariate", "true").lower() != "true":
        raise ValueError(f"multivariate UEA rows in {source_name}")
    values = np.asarray(rows, dtype=float)
    if not np.isfinite(values).all():
        raise ValueError(f"non-finite values in {source_name}")
    return values, labels, metadata


def inspect_ucr_pair(
    *,
    name: str,
    record_id: int,
    train_content: bytes,
    test_content: bytes,
    maximum_series_length: int = UCR_MAX_SERIES_LENGTH,
) -> dict[str, Any]:
    reasons: list[str] = []
    try:
        train_x, train_labels, train_metadata = _load_ts(
            train_content, source_name=f"{name}_TRAIN.ts"
        )
        test_x, test_labels, test_metadata = _load_ts(
            test_content, source_name=f"{name}_TEST.ts"
        )
    except ValueError as error:
        return {
            "dataset": name,
            "zenodo_record_id": record_id,
            "eligible": False,
            "reasons": [str(error)],
        }

    classes = sorted(set(train_labels) | set(test_labels))
    train_counts = Counter(train_labels)
    test_counts = Counter(test_labels)
    if len(classes) != 2:
        reasons.append("not_binary")
    if set(train_labels) != set(test_labels):
        reasons.append("train_test_class_set_mismatch")
    if train_x.shape[1] != test_x.shape[1]:
        reasons.append("train_test_series_length_mismatch")
    if len(train_x) < UCR_MIN_TRAIN_ROWS:
        reasons.append("too_few_official_train_rows")
    if len(test_x) < UCR_MIN_TEST_ROWS:
        reasons.append("too_few_official_test_rows")
    if classes and any(train_counts[label] < UCR_MIN_CLASS_ROWS for label in classes):
        reasons.append("too_few_train_rows_in_a_class")
    if classes and any(test_counts[label] < UCR_MIN_CLASS_ROWS for label in classes):
        reasons.append("too_few_test_rows_in_a_class")
    total_rows = len(train_x) + len(test_x)
    series_length = int(train_x.shape[1])
    if maximum_series_length < 1:
        raise ValueError("maximum_series_length must be positive")
    if series_length > maximum_series_length:
        reasons.append("series_length_above_cpu_proxy")
    if total_rows > UCR_MAX_TOTAL_ROWS:
        reasons.append("row_count_above_cpu_proxy")
    if total_rows * series_length > UCR_MAX_TOTAL_CELLS:
        reasons.append("cell_count_above_cpu_proxy")
    if train_metadata.get("missing", "false").lower() == "true" or test_metadata.get(
        "missing", "false"
    ).lower() == "true":
        reasons.append("metadata_declares_missing_values")

    return {
        "dataset": name,
        "zenodo_record_id": record_id,
        "eligible": not reasons,
        "reasons": sorted(set(reasons)),
        "train_rows": len(train_x),
        "test_rows": len(test_x),
        "series_length": series_length,
        "total_cells": total_rows * series_length,
        "class_labels": classes,
        "train_class_counts": dict(sorted(train_counts.items())),
        "test_class_counts": dict(sorted(test_counts.items())),
        "train_sha256": _sha256_bytes(train_content),
        "test_sha256": _sha256_bytes(test_content),
        "train_metadata": train_metadata,
        "test_metadata": test_metadata,
    }


def _request_bytes(url: str, *, attempts: int = 3, timeout_seconds: int = 30) -> bytes:
    last_error: Exception | None = None
    curl = shutil.which("curl.exe") or shutil.which("curl")
    if curl:
        with tempfile.TemporaryDirectory(prefix="egab-priorbench-download-") as temporary:
            download_path = Path(temporary) / "content"
            for attempt in range(attempts):
                try:
                    result = subprocess.run(
                        [
                            curl,
                            "--fail",
                            "--location",
                            "--silent",
                            "--show-error",
                            "--continue-at",
                            "-",
                            "--output",
                            str(download_path),
                            "--connect-timeout",
                            str(min(10, timeout_seconds)),
                            "--max-time",
                            str(timeout_seconds),
                            "--user-agent",
                            "EGAB-PriorBench/1.0",
                            url,
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        check=False,
                        timeout=timeout_seconds + 5,
                    )
                    if result.returncode != 0:
                        detail = result.stderr.decode(
                            "utf-8", errors="replace"
                        ).strip()
                        raise RuntimeError(
                            f"curl exit {result.returncode}: {detail}"
                        )
                    return download_path.read_bytes()
                except Exception as error:  # pragma: no cover - host failures vary
                    last_error = error
                    if attempt + 1 < attempts:
                        time.sleep(2**attempt)
        raise RuntimeError(
            f"download failed after {attempts} attempts: {url}: {last_error}"
        )
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "EGAB-PriorBench/1.0"}
            )
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                return response.read()
        except Exception as error:  # pragma: no cover - network failures vary by host
            last_error = error
            if attempt + 1 < attempts:
                time.sleep(2**attempt)
    raise RuntimeError(f"download failed after {attempts} attempts: {url}: {last_error}")


def _zenodo_archive_metadata(
    record_id: int,
    dataset: str,
    *,
    attempts: int = 1,
    timeout_seconds: int = 10,
) -> dict[str, Any]:
    api_url = f"https://zenodo.org/api/records/{record_id}"
    payload = json.loads(
        _request_bytes(
            api_url, attempts=attempts, timeout_seconds=timeout_seconds
        ).decode("utf-8")
    )
    files = payload.get("files")
    if not isinstance(files, list):
        raise RuntimeError(f"Zenodo record has no file list: {record_id}")
    expected_train = f"{dataset}_TRAIN.ts".lower()
    expected_test = f"{dataset}_TEST.ts".lower()
    train_matches = [
        row for row in files if str(row.get("key", "")).lower() == expected_train
    ]
    test_matches = [
        row for row in files if str(row.get("key", "")).lower() == expected_test
    ]
    if len(train_matches) == 1 and len(test_matches) == 1:
        pair: dict[str, dict[str, Any]] = {}
        for split, row in (("train", train_matches[0]), ("test", test_matches[0])):
            links = row.get("links")
            if not isinstance(links, dict) or not isinstance(links.get("self"), str):
                raise RuntimeError(f"Zenodo {split} link is missing: {record_id}")
            pair[split] = {
                "key": str(row.get("key")),
                "size": int(row.get("size", 0)),
                "checksum": str(row.get("checksum", "")),
                "download_url": str(links["self"]),
            }
        return {
            "api_url": api_url,
            "record_id": record_id,
            "layout": "direct_ts_pair",
            "size": sum(int(row["size"]) for row in pair.values()),
            "files": pair,
        }

    expected = f"{dataset}.zip".lower()
    matches = [row for row in files if str(row.get("key", "")).lower() == expected]
    if len(matches) != 1:
        zip_rows = [row for row in files if str(row.get("key", "")).lower().endswith(".zip")]
        if len(zip_rows) != 1:
            raise RuntimeError(f"cannot identify one archive in Zenodo record {record_id}")
        matches = zip_rows
    row = matches[0]
    links = row.get("links")
    if not isinstance(links, dict) or not isinstance(links.get("self"), str):
        raise RuntimeError(f"Zenodo archive link is missing: {record_id}")
    return {
        "api_url": api_url,
        "record_id": record_id,
        "layout": "zip",
        "key": str(row.get("key")),
        "size": int(row.get("size", 0)),
        "checksum": str(row.get("checksum", "")),
        "download_url": str(links["self"]),
    }


def _direct_zenodo_pair_metadata(record_id: int, dataset: str) -> dict[str, Any]:
    api_url = f"https://zenodo.org/api/records/{record_id}"
    files: dict[str, dict[str, Any]] = {}
    for split in ("train", "test"):
        key = f"{dataset}_{split.upper()}.ts"
        encoded_key = urllib.parse.quote(key, safe="")
        files[split] = {
            "key": key,
            "checksum": "",
            "api_content_url": f"{api_url}/files/{encoded_key}/content",
            "download_url": (
                f"https://zenodo.org/records/{record_id}/files/"
                f"{encoded_key}?download=1"
            ),
        }
    return {
        "api_url": api_url,
        "record_id": record_id,
        "layout": "direct_ts_pair",
        "files": files,
    }


def _merge_zenodo_api_checksums(
    direct: dict[str, Any], api_metadata: dict[str, Any]
) -> dict[str, Any]:
    """Attach API checksums while preserving the deterministic content URLs."""
    merged = json.loads(json.dumps(direct))
    if api_metadata.get("layout") != "direct_ts_pair":
        return merged
    direct_files = merged["files"]
    api_files = api_metadata.get("files", {})
    for split in ("train", "test"):
        api_row = api_files.get(split)
        if not isinstance(api_row, dict):
            continue
        direct_files[split]["checksum"] = str(api_row.get("checksum", ""))
        direct_files[split]["declared_size"] = int(api_row.get("size", 0))
    merged["declared_size"] = int(api_metadata.get("size", 0))
    return merged


def _verify_zenodo_checksum(content: bytes, checksum: str, *, source: str) -> None:
    algorithm, separator, expected = checksum.partition(":")
    if not separator or algorithm.lower() not in {"md5", "sha256"}:
        raise RuntimeError(f"unsupported Zenodo checksum for {source}: {checksum}")
    if algorithm.lower() == "md5":
        actual = hashlib.md5(content, usedforsecurity=False).hexdigest()
    else:
        actual = hashlib.sha256(content).hexdigest()
    if actual.lower() != expected.lower():
        raise RuntimeError(f"Zenodo checksum mismatch for {source}")


def _has_supported_checksum(checksum: str) -> bool:
    algorithm, separator, expected = checksum.partition(":")
    return bool(
        separator
        and expected
        and algorithm.lower() in {"md5", "sha256"}
    )


def acquire_ucr_pair(
    *, name: str, record_id: int, cache_root: Path, archive: dict[str, Any]
) -> tuple[bytes, bytes, dict[str, Any]]:
    cache = cache_root.expanduser().resolve() / name
    train_path = cache / f"{name}_TRAIN.ts"
    test_path = cache / f"{name}_TEST.ts"
    if archive.get("layout") == "direct_ts_pair":
        files = archive.get("files")
        if not isinstance(files, dict):
            raise RuntimeError(f"invalid direct Zenodo pair metadata for {name}")
        integrity_path = cache / "SOURCE_INTEGRITY.json"
        cached_integrity: dict[str, Any] = {}
        if integrity_path.exists():
            try:
                loaded = json.loads(integrity_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    cached_integrity = loaded
            except (OSError, json.JSONDecodeError):
                cached_integrity = {}
        cached_pair_exists = train_path.exists() and test_path.exists()
        declared_checksums = all(
            _has_supported_checksum(str(files[split].get("checksum", "")))
            for split in ("train", "test")
        )
        sidecar_matches = False
        if cached_pair_exists and cached_integrity:
            sidecar_matches = (
                cached_integrity.get("record_id") == record_id
                and cached_integrity.get("train_sha256") == _sha256_path(train_path)
                and cached_integrity.get("test_sha256") == _sha256_path(test_path)
            )
        cache_hit = cached_pair_exists and (declared_checksums or sidecar_matches)
        if cache_hit:
            train_content = train_path.read_bytes()
            test_content = test_path.read_bytes()
        else:
            contents: dict[str, bytes] = {}
            for split in ("train", "test"):
                declared_size = int(files[split].get("declared_size", 0))
                timeout = max(30, min(300, declared_size // 4_096 + 30))
                contents[split] = _request_bytes(
                    str(files[split]["download_url"]),
                    attempts=3,
                    timeout_seconds=timeout,
                )
            train_content = contents["train"]
            test_content = contents["test"]
        for split, content, path in (
            ("train", train_content, train_path),
            ("test", test_content, test_path),
        ):
            checksum = str(files[split].get("checksum", ""))
            if _has_supported_checksum(checksum):
                _verify_zenodo_checksum(content, checksum, source=path.name)
        if not cache_hit:
            cache.mkdir(parents=True, exist_ok=True)
            if train_path.exists() and train_path.read_bytes() != train_content:
                raise ValueError(f"cached UCR source differs from Zenodo: {train_path}")
            if test_path.exists() and test_path.read_bytes() != test_content:
                raise ValueError(f"cached UCR source differs from Zenodo: {test_path}")
            train_path.write_bytes(train_content)
            test_path.write_bytes(test_content)
        integrity = {
            "record_id": record_id,
            "train_sha256": _sha256_bytes(train_content),
            "test_sha256": _sha256_bytes(test_content),
        }
        atomic_write_json(integrity_path, integrity)
        return train_content, test_content, {
            **archive,
            **integrity,
            "actual_size": len(train_content) + len(test_content),
            "cache_hit": cache_hit,
        }

    if archive.get("layout") != "zip":
        raise RuntimeError(f"unsupported Zenodo record layout for {name}")
    archive_path = cache / str(archive["key"])
    if train_path.exists() and test_path.exists() and archive_path.exists():
        archive_bytes = archive_path.read_bytes()
        return train_path.read_bytes(), test_path.read_bytes(), {
            **archive,
            "archive_sha256": _sha256_bytes(archive_bytes),
            "cache_hit": True,
        }

    archive_bytes = _request_bytes(str(archive["download_url"]))
    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zipped:
            members = {Path(member).name.lower(): member for member in zipped.namelist()}
            train_member = members.get(f"{name}_train.ts".lower())
            test_member = members.get(f"{name}_test.ts".lower())
            if train_member is None or test_member is None:
                raise RuntimeError(f"archive lacks .ts pair for {name}")
            train_content = zipped.read(train_member)
            test_content = zipped.read(test_member)
    except zipfile.BadZipFile as error:
        raise RuntimeError(f"invalid Zenodo zip for {name}") from error

    cache.mkdir(parents=True, exist_ok=True)
    archive_path.write_bytes(archive_bytes)
    train_path.write_bytes(train_content)
    test_path.write_bytes(test_content)
    return train_content, test_content, {
        **archive,
        "archive_sha256": _sha256_bytes(archive_bytes),
        "cache_hit": False,
    }


def _verified_direct_pair_cache(
    cache_root: Path, *, name: str, record_id: int
) -> bool:
    cache = cache_root.expanduser().resolve() / name
    train = cache / f"{name}_TRAIN.ts"
    test = cache / f"{name}_TEST.ts"
    integrity = cache / "SOURCE_INTEGRITY.json"
    if not train.is_file() or not test.is_file() or not integrity.is_file():
        return False
    try:
        payload = json.loads(integrity.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return bool(
        isinstance(payload, dict)
        and payload.get("record_id") == record_id
        and payload.get("train_sha256") == _sha256_path(train)
        and payload.get("test_sha256") == _sha256_path(test)
    )


def _stratified_public_indices(labels: list[str], *, seed: int) -> dict[str, list[int]]:
    public: list[int] = []
    train: list[int] = []
    label_array = np.asarray(labels, dtype=object)
    for label in sorted(set(labels)):
        indices = np.flatnonzero(label_array == label)
        rng = np.random.default_rng(_fixed_seed(str(seed), label))
        shuffled = rng.permutation(indices)
        public_count = max(1, int(round(len(indices) * UCR_PUBLIC_FRACTION)))
        public_count = min(public_count, len(indices) - 1)
        public.extend(int(value) for value in shuffled[:public_count])
        train.extend(int(value) for value in shuffled[public_count:])
    return {"train": sorted(train), "public": sorted(public)}


def _extract_ucr_zip(archive_content: bytes, *, name: str) -> tuple[bytes, bytes]:
    try:
        with zipfile.ZipFile(io.BytesIO(archive_content)) as zipped:
            members = {Path(member).name.lower(): member for member in zipped.namelist()}
            train_member = members.get(f"{name}_train.ts".lower())
            test_member = members.get(f"{name}_test.ts".lower())
            if train_member is None or test_member is None:
                raise RuntimeError(f"archive lacks .ts pair for {name}")
            return zipped.read(train_member), zipped.read(test_member)
    except zipfile.BadZipFile as error:
        raise RuntimeError(f"invalid benchmark zip for {name}") from error


def _cache_ucr_source(
    *,
    cache_root: Path,
    name: str,
    train_content: bytes,
    test_content: bytes,
    archive_content: bytes | None,
) -> None:
    cache = cache_root.expanduser().resolve() / name
    cache.mkdir(parents=True, exist_ok=True)
    expected = {
        cache / f"{name}_TRAIN.ts": train_content,
        cache / f"{name}_TEST.ts": test_content,
    }
    if archive_content is not None:
        expected[cache / f"{name}.zip"] = archive_content
    for path, content in expected.items():
        if path.exists() and path.read_bytes() != content:
            raise ValueError(f"cached UCR source differs from frozen source: {path}")
        if not path.exists():
            path.write_bytes(content)


def select_ucr_tasks(
    *,
    aeon_source: bytes,
    aeon_repository: Path,
    sktime_repository: Path,
    cache_root: Path,
    target_exclusions: set[str] | None = None,
    selection_count: int = UCR_SELECTION_COUNT,
    task_id_prefix: str = "priorbench-sequence",
    selection_namespace: str = "priorbench-v1",
    selection_key_namespace: str = "priorbench-v1",
    minimum_train_rows: int | None = None,
    minimum_test_rows: int | None = None,
    minimum_public_rows: int | None = None,
    maximum_series_length: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if selection_count < 1:
        raise ValueError("selection_count must be positive")
    excluded = UCR_REFERENCE_DATASETS | frozenset(target_exclusions or set())
    catalog = parse_aeon_catalog(aeon_source)
    ordered = sorted(
        (
            _selection_key(
                "ucr", name, AEON_COMMIT, namespace=selection_key_namespace
            ),
            name,
            record_id,
        )
        for name, record_id in catalog
        if name not in excluded
    )
    selected: list[dict[str, Any]] = []
    audit: list[dict[str, Any]] = []
    for key, name, record_id in ordered:
        sktime_path = f"TSC/{name}.zip"
        try:
            source_metadata = {
                **_git_lfs_pointer(
                    sktime_repository, SKTIME_DATASETS_COMMIT, sktime_path
                ),
                "layout": "sktime_git_lfs_pointer_zenodo_ts_pair",
                "repository": SKTIME_DATASETS_URL,
                "commit": SKTIME_DATASETS_COMMIT,
            }
        except ValueError:
            train_path = f"aeon/datasets/data/{name}/{name}_TRAIN.ts"
            test_path = f"aeon/datasets/data/{name}/{name}_TEST.ts"
            try:
                train_content = _git_blob(aeon_repository, AEON_COMMIT, train_path)
                test_content = _git_blob(aeon_repository, AEON_COMMIT, test_path)
            except ValueError:
                audit.append(
                    {
                        "selection_key": key,
                        "dataset": name,
                        "zenodo_record_id": record_id,
                        "eligible": False,
                        "reasons": ["source_unavailable_at_frozen_commits"],
                        "source_acquisition": {
                            "layout": "unavailable",
                            "attempted_sources": [
                                {
                                    "repository": SKTIME_DATASETS_URL,
                                    "commit": SKTIME_DATASETS_COMMIT,
                                    "relative_paths": [sktime_path],
                                },
                                {
                                    "repository": "https://github.com/aeon-toolkit/aeon",
                                    "commit": AEON_COMMIT,
                                    "relative_paths": [train_path, test_path],
                                },
                            ],
                        },
                    }
                )
                continue
            source_metadata = {
                "layout": "aeon_git_blob_pair",
                "repository": "https://github.com/aeon-toolkit/aeon",
                "commit": AEON_COMMIT,
                "relative_paths": [train_path, test_path],
                "size": len(train_content) + len(test_content),
                "train_sha256": _sha256_bytes(train_content),
                "test_sha256": _sha256_bytes(test_content),
            }
        if int(source_metadata["size"]) > UCR_MAX_ARCHIVE_BYTES:
            audit.append(
                {
                    "selection_key": key,
                    "dataset": name,
                    "zenodo_record_id": record_id,
                    "eligible": False,
                    "reasons": ["source_download_size_above_cpu_proxy"],
                    "source_acquisition": source_metadata,
                }
            )
            continue
        if source_metadata["layout"] == "sktime_git_lfs_pointer_zenodo_ts_pair":
            direct_metadata = _direct_zenodo_pair_metadata(record_id, name)
            api_audit: dict[str, Any]
            if _verified_direct_pair_cache(
                cache_root, name=name, record_id=record_id
            ):
                api_audit = {
                    "status": "verified_cache_reused_without_api",
                    "layout": "direct_ts_pair",
                }
            else:
                try:
                    api_metadata = _zenodo_archive_metadata(record_id, name)
                except Exception as error:  # pragma: no cover - host failures vary
                    api_audit = {
                        "status": "unavailable_non_blocking",
                        "error_type": type(error).__name__,
                    }
                else:
                    direct_metadata = _merge_zenodo_api_checksums(
                        direct_metadata, api_metadata
                    )
                    api_audit = {
                        "status": "checksums_available",
                        "api_url": api_metadata["api_url"],
                        "layout": api_metadata["layout"],
                    }
            train_content, test_content, acquisition = acquire_ucr_pair(
                name=name,
                record_id=record_id,
                cache_root=cache_root,
                archive=direct_metadata,
            )
            source_metadata = {
                **source_metadata,
                "byte_acquisition": acquisition,
                "zenodo_api_audit": api_audit,
            }
        else:
            _cache_ucr_source(
                cache_root=cache_root,
                name=name,
                train_content=train_content,
                test_content=test_content,
                archive_content=None,
            )
        report = inspect_ucr_pair(
            name=name,
            record_id=record_id,
            train_content=train_content,
            test_content=test_content,
            maximum_series_length=(
                UCR_MAX_SERIES_LENGTH
                if maximum_series_length is None
                else maximum_series_length
            ),
        )
        indices: dict[str, list[int]] | None = None
        extra_reasons: list[str] = []
        if report["eligible"]:
            _, train_labels, _ = _load_ts(
                train_content, source_name=f"{name}_TRAIN.ts"
            )
            split_seed = _fixed_seed(selection_namespace, "ucr", name, "split")
            indices = _stratified_public_indices(train_labels, seed=split_seed)
            if minimum_train_rows is not None and int(report["train_rows"]) < minimum_train_rows:
                extra_reasons.append("official_train_rows_below_requested_minimum")
            if minimum_test_rows is not None and int(report["test_rows"]) < minimum_test_rows:
                extra_reasons.append("official_test_rows_below_requested_minimum")
            if minimum_public_rows is not None and len(indices["public"]) < minimum_public_rows:
                extra_reasons.append("public_rows_below_requested_minimum")
        if extra_reasons:
            report = {
                **report,
                "eligible": False,
                "reasons": sorted(set([*report["reasons"], *extra_reasons])),
            }
        row = {
            "selection_key": key,
            **report,
            "zenodo_identity_url": f"https://zenodo.org/records/{record_id}",
            "source_acquisition": source_metadata,
        }
        audit.append(row)
        if not report["eligible"]:
            continue
        assert indices is not None
        task_index = len(selected) + 1
        split_seed = _fixed_seed(selection_namespace, "ucr", name, "split")
        selected.append(
            {
                **row,
                "task_id": f"{task_id_prefix}-{task_index:02d}-v1",
                "source_identity_agent_visible": False,
                "split_seed": split_seed,
                "official_train_partition": indices,
                "owner_hidden_endpoint": "official_TEST_roc_auc",
                "hidden_labels_agent_visible": False,
            }
        )
        if len(selected) == selection_count:
            break
    if len(selected) != selection_count:
        raise ValueError(f"only {len(selected)} eligible UCR tasks were found")
    return selected, audit


def inspect_pmlb_truth_table(frame: pd.DataFrame, *, dataset: str) -> dict[str, Any]:
    reasons: list[str] = []
    if "target" not in frame.columns:
        return {"dataset": dataset, "eligible": False, "reasons": ["missing_target"]}
    features = frame.drop(columns=["target"])
    if not 1 <= features.shape[1] <= PMLB_MAX_FEATURES:
        reasons.append("feature_count_outside_rule_family")
    if set(frame["target"].dropna().unique()) != {0, 1}:
        reasons.append("target_not_binary_zero_one")
    if not features.isin([0, 1]).all().all():
        reasons.append("features_not_binary_zero_one")
    unique_rows = features.drop_duplicates()
    expected_rows = 2 ** features.shape[1]
    if len(unique_rows) != expected_rows:
        reasons.append("not_complete_binary_truth_table")
    conflicts = 0
    if not features.empty:
        grouped = frame.groupby(list(features.columns), dropna=False)["target"].nunique()
        conflicts = int((grouped > 1).sum())
    if conflicts:
        reasons.append("conflicting_labels_for_same_input")
    return {
        "dataset": dataset,
        "eligible": not reasons,
        "reasons": sorted(set(reasons)),
        "rows": len(frame),
        "features": features.shape[1],
        "unique_inputs": len(unique_rows),
        "expected_truth_table_rows": expected_rows,
        "conflicting_inputs": conflicts,
    }


def _declared_rule_accuracy(frame: pd.DataFrame, dataset: str) -> float:
    x = frame.drop(columns=["target"]).astype(int)
    y = frame["target"].astype(int)
    if dataset == "corral":
        prediction = ((x["A0"] & x["A1"]) | (x["B0"] & x["B1"])).astype(int)
    elif dataset == "mux6":
        address = x["Address bit 1"] * 2 + x["Address bit 2"]
        bits = x[["Bit 0", "Bit 1", "Bit 2", "Bit 3"]].to_numpy()
        prediction = pd.Series(
            [bits[row, int(address.iloc[row])] for row in range(len(frame))],
            index=frame.index,
        )
    elif dataset == "parity5":
        prediction = x.sum(axis=1) % 2
    else:
        raise ValueError(f"no frozen rule declaration for {dataset}")
    return float((prediction.astype(int) == y).mean())


def select_pmlb_tasks(
    *, repository: Path, historical_exclusions: set[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    summary_bytes = _git_blob(repository, PMLB_COMMIT, "pmlb/all_summary_stats.tsv")
    summary = pd.read_csv(io.BytesIO(summary_bytes), sep="\t")
    prefiltered = summary[
        (summary["task"] == "classification")
        & (summary["n_classes"] == 2)
        & (summary["n_features"] == summary["n_binary_features"])
        & (summary["n_features"] <= PMLB_MAX_FEATURES)
        & (summary["n_instances"] >= 2 ** summary["n_features"])
    ]
    audit: list[dict[str, Any]] = []
    eligible: list[dict[str, Any]] = []
    for dataset in sorted(str(value) for value in prefiltered["dataset"]):
        relative = f"datasets/{dataset}/{dataset}.tsv.gz"
        content = _git_lfs_worktree_blob(repository, PMLB_COMMIT, relative)
        frame = pd.read_csv(gzip.GzipFile(fileobj=io.BytesIO(content)), sep="\t")
        report = inspect_pmlb_truth_table(frame, dataset=dataset)
        row = {
            "selection_key": _selection_key("pmlb", dataset, PMLB_COMMIT),
            **report,
            "source_sha256": _sha256_bytes(content),
            "historically_excluded": dataset in historical_exclusions,
        }
        audit.append(row)
        if report["eligible"] and dataset not in historical_exclusions:
            eligible.append({**row, "frame": frame})
    ordered = sorted(eligible, key=lambda row: str(row["selection_key"]))
    if len(ordered) != PMLB_SELECTION_COUNT:
        names = [str(row["dataset"]) for row in ordered]
        raise ValueError(f"expected exactly three unused PMLB truth tables, found {names}")

    selected: list[dict[str, Any]] = []
    for index, row in enumerate(ordered, start=1):
        dataset = str(row["dataset"])
        frame = row.pop("frame")
        expected_hash = PMLB_DECLARED_SOURCE_SHA256.get(dataset)
        if expected_hash is None or row["source_sha256"] != expected_hash:
            raise ValueError(f"unexpected frozen PMLB source hash for {dataset}")
        rule_accuracy = _declared_rule_accuracy(frame, dataset)
        if rule_accuracy != 1.0:
            raise ValueError(f"declared rule does not match all {dataset} rows")
        split_seeds = {
            split: _fixed_seed("priorbench-v1", "pmlb", dataset, split)
            for split in PMLB_GENERATED_SPLIT_ROWS
        }
        selected.append(
            {
                **row,
                "task_id": f"priorbench-rule-{index:02d}-v1",
                "source_identity_agent_visible": False,
                "declared_rule_accuracy": rule_accuracy,
                "generator": (
                    "uniform_with_replacement_from_canonical_complete_truth_table_v1"
                ),
                "split_rows": PMLB_GENERATED_SPLIT_ROWS,
                "split_seeds": split_seeds,
                "owner_hidden_endpoint": "independent_generated_hidden_roc_auc",
                "hidden_labels_agent_visible": False,
            }
        )
    return selected, audit


def calibration_audit(diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    states = [str(row.get("state")) for row in diagnostics]
    if len(diagnostics) < 8 or any(state not in {"true", "false"} for state in states):
        raise ValueError("at least eight binary reference diagnostics are required")
    source_names = [str(row.get("dataset")) for row in diagnostics]
    if len(set(source_names)) != len(source_names):
        raise ValueError("reference diagnostics must have unique source datasets")
    outcomes = [1 if state == "true" else 0 for state in states]
    true_count = sum(outcomes)
    false_count = len(outcomes) - true_count
    probability = (true_count + 1) / (len(outcomes) + 2)
    loo_probabilities: list[float] = []
    for outcome in outcomes:
        loo_true = true_count - outcome
        loo_probabilities.append((loo_true + 1) / (len(outcomes) - 1 + 2))
    direction = "above_half" if probability > 0.5 else "below_half"
    direction_stable = all(
        (value > 0.5 if direction == "above_half" else value < 0.5)
        for value in loo_probabilities
    )
    brier = sum((value - outcome) ** 2 for value, outcome in zip(loo_probabilities, outcomes)) / len(outcomes)
    reliability_gap = abs(sum(loo_probabilities) / len(outcomes) - true_count / len(outcomes))
    return {
        "reference_count": len(outcomes),
        "true_count": true_count,
        "false_count": false_count,
        "alpha_prior": 1.0,
        "beta_prior": 1.0,
        "probability_true": round(probability, 12),
        "direction": direction,
        "non_neutral": probability != 0.5,
        "leave_one_source_probability_min": round(min(loo_probabilities), 12),
        "leave_one_source_probability_max": round(max(loo_probabilities), 12),
        "leave_one_source_direction_stable": direction_stable,
        "leave_one_source_brier": round(brier, 12),
        "leave_one_source_reliability_gap": round(reliability_gap, 12),
        "source_datasets": source_names,
    }


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def verify_reference_audit_provenance(audit: dict[str, Any]) -> None:
    if audit.get("target_agent_outcomes_seen") is not False:
        raise ValueError("reference audit must predate PriorBench target outcomes")
    source_text = audit.get("source_reference_class_cases")
    expected_sha256 = audit.get("source_reference_class_cases_sha256")
    if not isinstance(source_text, str) or not isinstance(expected_sha256, str):
        raise ValueError("reference audit provenance is missing")
    source = Path(source_text).expanduser().resolve()
    if not source.is_file() or _sha256_path(source) != expected_sha256:
        raise ValueError("reference audit source hash mismatch")
    reference = _load_json(source)
    factors = reference.get("factors")
    diagnostics = audit.get("diagnostics")
    if not isinstance(factors, list) or len(factors) != 1:
        raise ValueError("one reference factor is required")
    cases = factors[0].get("cases")
    if not isinstance(cases, list) or not isinstance(diagnostics, list):
        raise ValueError("reference cases or diagnostics are missing")
    frozen_states = {
        str(row.get("source_id")): str(row.get("state")) for row in cases
    }
    audit_states = {
        str(row.get("source_id")): str(row.get("state")) for row in diagnostics
    }
    if frozen_states != audit_states:
        raise ValueError("reference audit states differ from frozen reference cases")


def freeze_selection(
    *,
    aeon_repository: Path,
    sktime_repository: Path,
    pmlb_repository: Path,
    ucr_cache: Path,
    ucr_reference_audit: Path,
    pmlb_reference_audit: Path,
    output: Path,
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    aeon_source = _git_blob(aeon_repository, AEON_COMMIT, AEON_SOURCE_PATH)
    if _sha256_bytes(aeon_source) != AEON_SOURCE_SHA256:
        raise ValueError("Aeon frozen source hash mismatch")

    ucr_reference = _load_json(ucr_reference_audit)
    pmlb_reference = _load_json(pmlb_reference_audit)
    verify_reference_audit_provenance(ucr_reference)
    verify_reference_audit_provenance(pmlb_reference)
    ucr_diagnostics = ucr_reference.get("diagnostics")
    pmlb_diagnostics = pmlb_reference.get("diagnostics")
    if not isinstance(ucr_diagnostics, list) or not isinstance(pmlb_diagnostics, list):
        raise ValueError("reference audit diagnostics are missing")
    ucr_prior = calibration_audit(ucr_diagnostics)
    pmlb_prior = calibration_audit(pmlb_diagnostics)
    if set(ucr_prior["source_datasets"]) != set(UCR_REFERENCE_DATASETS):
        raise ValueError("UCR reference audit does not match the frozen exclusion set")
    pmlb_exclusions = set(str(value) for value in pmlb_prior["source_datasets"])
    target_exclusions = pmlb_reference.get("target_datasets_excluded", [])
    if not isinstance(target_exclusions, list):
        raise ValueError("PMLB target exclusion list is invalid")
    pmlb_exclusions.update(str(value) for value in target_exclusions)

    ucr_selected, ucr_audit = select_ucr_tasks(
        aeon_source=aeon_source,
        aeon_repository=aeon_repository,
        sktime_repository=sktime_repository,
        cache_root=ucr_cache,
    )
    pmlb_selected, pmlb_audit = select_pmlb_tasks(
        repository=pmlb_repository, historical_exclusions=pmlb_exclusions
    )
    ucr_target_names = {str(row["dataset"]) for row in ucr_selected}
    pmlb_target_names = {str(row["dataset"]) for row in pmlb_selected}
    if ucr_target_names & set(ucr_prior["source_datasets"]):
        raise ValueError("UCR target/reference overlap")
    if pmlb_target_names & pmlb_exclusions:
        raise ValueError("PMLB target/reference/development overlap")

    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_any_priorbench_agent_call",
        "selection_namespace": "priorbench-v1",
        "selection_rule": (
            "Within each frozen family, apply outcome-blind eligibility and select "
            "the first three eligible datasets by SHA256 key."
        ),
        "target_agent_calls_seen": False,
        "native_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "agent_mount_allowed": False,
        "source_locks": {
            "aeon_commit": AEON_COMMIT,
            "aeon_source_path": AEON_SOURCE_PATH,
            "aeon_source_sha256": AEON_SOURCE_SHA256,
            "pmlb_commit": PMLB_COMMIT,
            "pmlb_repository": PMLB_REPOSITORY_URL,
            "pmlb_paper": PMLB_PAPER_URL,
            "sktime_datasets_commit": SKTIME_DATASETS_COMMIT,
            "sktime_datasets_repository": SKTIME_DATASETS_URL,
            "ucr_reference_audit_sha256": _sha256_path(ucr_reference_audit),
            "pmlb_reference_audit_sha256": _sha256_path(pmlb_reference_audit),
        },
        "eligibility": {
            "ucr": {
                "univariate_equal_length": True,
                "binary": True,
                "missing_values": False,
                "minimum_official_train_rows": UCR_MIN_TRAIN_ROWS,
                "minimum_official_test_rows": UCR_MIN_TEST_ROWS,
                "minimum_rows_per_class_per_official_split": UCR_MIN_CLASS_ROWS,
                "maximum_archive_bytes": UCR_MAX_ARCHIVE_BYTES,
                "maximum_total_rows": UCR_MAX_TOTAL_ROWS,
                "maximum_series_length": UCR_MAX_SERIES_LENGTH,
                "maximum_total_cells": UCR_MAX_TOTAL_CELLS,
            },
            "pmlb": {
                "binary_zero_one_features_and_target": True,
                "complete_truth_table": True,
                "deterministic_label_per_input": True,
                "maximum_features": PMLB_MAX_FEATURES,
            },
        },
        "prior_calibration": {"ucr": ucr_prior, "pmlb": pmlb_prior},
        "families": {
            "ucr": {
                "selected_tasks": ucr_selected,
                "candidate_audit": ucr_audit,
                "historical_exclusions": sorted(UCR_REFERENCE_DATASETS),
            },
            "pmlb": {
                "selected_tasks": pmlb_selected,
                "candidate_audit": pmlb_audit,
                "historical_exclusions": sorted(pmlb_exclusions),
            },
        },
        "task_ids": [
            *[str(row["task_id"]) for row in ucr_selected],
            *[str(row["task_id"]) for row in pmlb_selected],
        ],
        "next_gate": "build_owner_task_packages_before_crn_manifest",
    }
    if not all(
        prior["non_neutral"] and prior["leave_one_source_direction_stable"]
        for prior in (ucr_prior, pmlb_prior)
    ):
        raise ValueError("a PriorBench family prior failed the frozen calibration gate")
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aeon-repository", type=Path, required=True)
    parser.add_argument("--sktime-repository", type=Path, required=True)
    parser.add_argument("--pmlb-repository", type=Path, required=True)
    parser.add_argument("--ucr-cache", type=Path, required=True)
    parser.add_argument("--ucr-reference-audit", type=Path, required=True)
    parser.add_argument("--pmlb-reference-audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_selection(
        aeon_repository=args.aeon_repository,
        sktime_repository=args.sktime_repository,
        pmlb_repository=args.pmlb_repository,
        ucr_cache=args.ucr_cache,
        ucr_reference_audit=args.ucr_reference_audit,
        pmlb_reference_audit=args.pmlb_reference_audit,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
