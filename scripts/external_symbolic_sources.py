#!/usr/bin/env python3
"""Audit PMLB equation sources for the external symbolic benchmark."""

from __future__ import annotations

import argparse
import ast
import csv
import gzip
import hashlib
import json
import math
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, TextIO

import numpy as np
import yaml

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.external_symbolic_catalog import behavior_fingerprint, canonical_expression, expression_hash


PMLB_REPOSITORY = "https://github.com/EpistasisLab/pmlb"
PMLB_GIT_REMOTE = PMLB_REPOSITORY + ".git"
PMLB_LICENSE = "MIT"
FEYNMAN_PAPER = "https://arxiv.org/abs/1905.11481"
STROGATZ_PAPER = "https://doi.org/10.1016/j.engappai.2016.07.004"
SUPPORTED_SOURCE_FUNCTIONS = {"abs", "cos", "exp", "log", "sin", "sqrt"}
FUNCTION_ALIASES = {"ln": "log", "arcsin": "asin", "arccos": "acos"}
NUMBER_PATTERN = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"


class SourceExclusion(ValueError):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _dataset_file(dataset_root: Path, dataset_name: str) -> Path:
    for suffix in [".tsv.gz", ".tsv"]:
        candidate = dataset_root / f"{dataset_name}{suffix}"
        if candidate.is_file():
            return candidate
    raise SourceExclusion("missing_committed_data")


def _open_tsv(path: Path) -> TextIO:
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open("r", encoding="utf-8", newline="")


def _feature_names(metadata: dict[str, Any]) -> list[str]:
    features = metadata.get("features")
    if not isinstance(features, list) or not features:
        raise SourceExclusion("missing_features")
    names: list[str] = []
    for item in features:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise SourceExclusion("invalid_feature_metadata")
        names.append(item["name"].strip())
    if len(names) != len(set(names)):
        raise SourceExclusion("duplicate_feature_name")
    return names


def _formula_line(description: object) -> str:
    if not isinstance(description, str):
        raise SourceExclusion("missing_description")
    for raw_line in description.splitlines():
        line = raw_line.strip()
        if "=" in line and not re.search(r"\bin\s*\[", line):
            left, right = line.split("=", 1)
            if left.strip() and right.strip():
                return f"{left.strip()} = {right.strip()}"
    raise SourceExclusion("missing_equation")


def _normalize_source_expression(formula: str, source_variables: list[str]) -> tuple[str, list[str], list[str]]:
    _, expression = formula.split("=", 1)
    normalized = expression.strip().replace("^", "**")
    notes = ["Renamed source variables to canonical xN names."]
    for source, target in FUNCTION_ALIASES.items():
        replaced = re.sub(rf"\b{re.escape(source)}\b", target, normalized)
        if replaced != normalized:
            notes.append(f"Normalized {source} to {target} before function support validation.")
            normalized = replaced
    cot_pattern = re.compile(r"\bcot\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)")
    normalized, cot_count = cot_pattern.subn(r"(cos(\1)/sin(\1))", normalized)
    if cot_count:
        notes.append("Rewrote cot(z) as cos(z)/sin(z).")
    normalized, pi_count = re.subn(r"\bpi\b", format(math.pi, ".17g"), normalized)
    if pi_count:
        notes.append("Replaced pi with its frozen IEEE-754 numeric value.")

    try:
        parsed = ast.parse(normalized, mode="eval")
    except SyntaxError as error:
        raise SourceExclusion("invalid_expression_syntax") from error
    calls = {
        node.func.id
        for node in ast.walk(parsed)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    unsupported = sorted(calls - SUPPORTED_SOURCE_FUNCTIONS)
    if unsupported:
        raise SourceExclusion(f"unsupported_function:{unsupported[0]}")

    referenced_names = {node.id for node in ast.walk(parsed) if isinstance(node, ast.Name)}
    used_source_variables = [name for name in source_variables if name in referenced_names]
    if not used_source_variables:
        raise SourceExclusion("equation_uses_no_declared_features")
    unused_source_variables = [name for name in source_variables if name not in referenced_names]
    if unused_source_variables:
        notes.append(f"Dropped unused source features: {', '.join(unused_source_variables)}.")
    mapping = {name: f"x{index}" for index, name in enumerate(used_source_variables)}

    class Rename(ast.NodeTransformer):
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id in mapping:
                return ast.copy_location(ast.Name(id=mapping[node.id], ctx=node.ctx), node)
            return node

    renamed = Rename().visit(parsed)
    ast.fix_missing_locations(renamed)
    canonical_variables = [mapping[name] for name in used_source_variables]
    try:
        canonical = canonical_expression(ast.unparse(renamed), canonical_variables)
    except ValueError as error:
        reason = str(error).replace(" ", "_")
        raise SourceExclusion(f"expression_rejected:{reason}") from error
    safe_canonical = str(canonical).replace("Abs(", "abs(")
    return safe_canonical, notes, used_source_variables


def _declared_ranges(description: object, variables: list[str]) -> dict[str, list[float]] | None:
    if not isinstance(description, str):
        return None
    ranges: dict[str, list[float]] = {}
    for variable in variables:
        match = re.search(
            rf"(?m)^\s*{re.escape(variable)}\s+in\s+\[\s*({NUMBER_PATTERN})\s*,\s*({NUMBER_PATTERN})\s*\]\s*$",
            description,
        )
        if match is None:
            return None
        low, high = float(match.group(1)), float(match.group(2))
        if not math.isfinite(low) or not math.isfinite(high) or not low < high:
            raise SourceExclusion(f"invalid_declared_range:{variable}")
        ranges[variable] = [low, high]
    return ranges


def _robust_data_ranges(data_path: Path, variables: list[str]) -> dict[str, list[float]]:
    values = {name: [] for name in variables}
    with _open_tsv(data_path) as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None or not set(variables).issubset(reader.fieldnames):
            raise SourceExclusion("data_header_missing_features")
        for row in reader:
            for variable in variables:
                try:
                    value = float(row[variable])
                except (KeyError, TypeError, ValueError) as error:
                    raise SourceExclusion(f"invalid_data_value:{variable}") from error
                if not math.isfinite(value):
                    raise SourceExclusion(f"nonfinite_data_value:{variable}")
                values[variable].append(value)
    ranges: dict[str, list[float]] = {}
    for variable, samples in values.items():
        if len(samples) < 2:
            raise SourceExclusion(f"insufficient_data_values:{variable}")
        low, high = np.quantile(np.asarray(samples, dtype=float), [0.005, 0.995]).tolist()
        if not low < high:
            raise SourceExclusion(f"degenerate_data_range:{variable}")
        ranges[variable] = [float(low), float(high)]
    return ranges


def _central_domain(full_domain: dict[str, list[float]], fraction: float) -> dict[str, list[float]]:
    domain: dict[str, list[float]] = {}
    for variable, (low, high) in full_domain.items():
        center = (low + high) / 2.0
        half_width = (high - low) * fraction / 2.0
        domain[variable] = [center - half_width, center + half_width]
    return domain


def derive_domains(metadata: dict[str, Any], data_path: Path, variables: list[str]) -> dict[str, Any]:
    declared = _declared_ranges(metadata.get("description"), variables)
    if declared is None:
        hidden = _robust_data_ranges(data_path, variables)
        domain_source = "committed_data_quantile_0.005_0.995"
    else:
        hidden = declared
        domain_source = "declared_metadata_ranges"
    return {
        "domain_source": domain_source,
        "train_domain_fraction": 0.6,
        "validation_domain_fraction": 0.8,
        "domains": {
            "train": _central_domain(hidden, 0.6),
            "validation": _central_domain(hidden, 0.8),
            "hidden": hidden,
        },
    }


def _source_family(dataset_name: str) -> str:
    if dataset_name.startswith("feynman_"):
        return "feynman"
    if dataset_name.startswith("strogatz_"):
        return "strogatz"
    raise SourceExclusion("unsupported_source_family")


def _first_https(value: object) -> str:
    if not isinstance(value, str):
        raise SourceExclusion("missing_official_source_url")
    match = re.search(r"https://[^\s]+", value)
    if match is None:
        raise SourceExclusion("missing_official_source_url")
    return match.group(0).rstrip(".,;)")


def _operators(expression: str) -> list[str]:
    parsed = ast.parse(expression, mode="eval")
    names: set[str] = set()
    operator_names = {
        ast.Add: "add",
        ast.Sub: "subtract",
        ast.Mult: "multiply",
        ast.Div: "divide",
        ast.Pow: "power",
    }
    for node in ast.walk(parsed):
        if isinstance(node, ast.BinOp):
            names.add(operator_names[type(node.op)])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            names.add(node.func.id)
    return sorted(names)


def _derived_seed(source_commit: str, dataset_name: str) -> int:
    digest = hashlib.sha256(f"{source_commit}:{dataset_name}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def read_pmlb_candidate(pmlb_root: Path, dataset_name: str, source_commit: str) -> dict[str, Any]:
    dataset_root = pmlb_root / "datasets" / dataset_name
    metadata_path = dataset_root / "metadata.yaml"
    if not metadata_path.is_file():
        raise SourceExclusion("missing_metadata")
    data_path = _dataset_file(dataset_root, dataset_name)
    try:
        metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise SourceExclusion("invalid_metadata_yaml") from error
    if not isinstance(metadata, dict):
        raise SourceExclusion("invalid_metadata_object")
    if metadata.get("dataset") != dataset_name:
        raise SourceExclusion("metadata_dataset_mismatch")
    if metadata.get("task") != "regression":
        raise SourceExclusion("not_regression")
    metadata_variables = _feature_names(metadata)
    formula = _formula_line(metadata.get("description"))
    canonical, notes, source_variables = _normalize_source_expression(formula, metadata_variables)
    canonical_variables = [f"x{index}" for index in range(len(source_variables))]
    domain_payload = derive_domains(metadata, data_path, source_variables)
    canonical_domains = {
        split: {
            f"x{index}": bounds
            for index, variable in enumerate(source_variables)
            for bounds in [domain_payload["domains"][split][variable]]
        }
        for split in ["train", "validation", "hidden"]
    }
    family = _source_family(dataset_name)
    paper_url = FEYNMAN_PAPER if family == "feynman" else STROGATZ_PAPER
    try:
        canonical_expression_hash = expression_hash(canonical, canonical_variables)
        canonical_behavior_hash = behavior_fingerprint(
            canonical, canonical_variables, canonical_domains["hidden"]
        )
    except ValueError as error:
        if "non-finite probe values" in str(error):
            raise SourceExclusion("nonfinite_probe") from error
        raise SourceExclusion("fingerprint_rejected") from error
    return {
        "problem_id": f"pmlb-{dataset_name}",
        "source": {
            "family": family,
            "dataset_name": dataset_name,
            "repository_url": PMLB_REPOSITORY,
            "source_commit": source_commit,
            "metadata_url": f"{PMLB_REPOSITORY}/blob/{source_commit}/datasets/{dataset_name}/metadata.yaml",
            "metadata_sha256": _sha256(metadata_path),
            "paper_url": paper_url,
            "official_source_url": _first_https(metadata.get("source")),
        },
        "license": {
            "name": PMLB_LICENSE,
            "url": f"{PMLB_REPOSITORY}/blob/{source_commit}/LICENSE",
            "redistribution_note": "Generated samples only; no committed PMLB data rows are redistributed.",
        },
        "equation": {
            "original": formula,
            "canonical": canonical,
            "normalization_notes": notes,
        },
        "variables": [
            {"source_name": variable, "canonical_name": f"x{index}"}
            for index, variable in enumerate(source_variables)
        ],
        "sampling": {
            "sampler": "uniform",
            "seed": _derived_seed(source_commit, dataset_name),
            "target_noise": 0.0,
            "row_counts": {"train": 96, "validation": 96, "hidden": 192},
            "domain_source": domain_payload["domain_source"],
            "train_domain_fraction": domain_payload["train_domain_fraction"],
            "validation_domain_fraction": domain_payload["validation_domain_fraction"],
            "domains": canonical_domains,
        },
        "hashes": {
            "expression_sha256": canonical_expression_hash,
            "behavior_sha256": canonical_behavior_hash,
        },
        "source_tags": {
            "source_family": family,
            "operators": _operators(canonical),
            "variable_count": len(source_variables),
        },
    }


def _verify_checkout(pmlb_root: Path, source_commit: str) -> dict[str, str]:
    def git(*args: str) -> str:
        completed = subprocess.run(
            ["git", "-C", str(pmlb_root), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        return completed.stdout.strip()

    try:
        head = git("rev-parse", "HEAD")
        remote = git("remote", "get-url", "origin")
        status = git("status", "--short")
    except (OSError, subprocess.CalledProcessError) as error:
        raise ValueError("PMLB source root must be a readable Git checkout") from error
    if head != source_commit:
        raise ValueError(f"PMLB checkout HEAD {head} does not match source commit {source_commit}")
    if remote.rstrip("/") not in {PMLB_REPOSITORY, PMLB_GIT_REMOTE}:
        raise ValueError(f"unexpected PMLB origin: {remote}")
    if status:
        raise ValueError("PMLB checkout must be clean")
    return {"head": head, "origin": remote, "status": "clean"}


def audit_source_pool(pmlb_root: Path, source_commit: str, *, verify_checkout: bool = True) -> dict[str, Any]:
    checkout = _verify_checkout(pmlb_root, source_commit) if verify_checkout else {
        "head": source_commit,
        "origin": PMLB_GIT_REMOTE,
        "status": "verification_skipped_for_fixture",
    }
    dataset_root = pmlb_root / "datasets"
    if not dataset_root.is_dir():
        raise ValueError("PMLB checkout has no datasets directory")
    names = sorted(
        path.name
        for path in dataset_root.iterdir()
        if path.is_dir() and (path.name.startswith("feynman_") or path.name.startswith("strogatz_"))
    )
    considered = Counter("feynman" if name.startswith("feynman_") else "strogatz" for name in names)
    candidates: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for dataset_name in names:
        try:
            candidate = read_pmlb_candidate(pmlb_root, dataset_name, source_commit)
            variable_count = len(candidate["variables"])
            if variable_count > 4:
                raise SourceExclusion(f"too_many_variables:{variable_count}")
            candidates.append(candidate)
        except SourceExclusion as error:
            excluded.append({"dataset_name": dataset_name, "reason": error.reason})
    return {
        "contract_version": "egab.external_symbolic_source_audit.v1",
        "status": "ok",
        "source_repository": PMLB_REPOSITORY,
        "source_commit": source_commit,
        "checkout": checkout,
        "considered_counts": {family: considered.get(family, 0) for family in ["feynman", "strogatz"]},
        "candidate_count": len(candidates),
        "excluded_count": len(excluded),
        "candidates": candidates,
        "excluded": excluded,
    }


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pmlb-root", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--audit-out", type=Path, required=True)
    args = parser.parse_args(argv)
    report = audit_source_pool(args.pmlb_root.expanduser().resolve(), args.source_commit)
    _write_json(args.audit_out.expanduser().resolve(), report)
    print(json.dumps({"status": report["status"], "audit_out": str(args.audit_out), "candidate_count": report["candidate_count"], "excluded_count": report["excluded_count"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
