#!/usr/bin/env python3
"""Shared EGAB configuration validation helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_repair_templates(path: Path) -> dict[str, Any]:
    path = path.expanduser().resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {
            "status": "failed",
            "repair_templates_path": str(path),
            "template_count": 0,
            "templates": {},
            "findings": [str(error)],
        }
    if not isinstance(payload, dict):
        return {
            "status": "failed",
            "repair_templates_path": str(path),
            "template_count": 0,
            "templates": {},
            "findings": [f"repair template file must contain a JSON object: {path}"],
        }
    templates = {str(key): str(value) for key, value in payload.items()}
    return {
        "status": "ok",
        "repair_templates_path": str(path),
        "template_count": len(templates),
        "templates": templates,
        "findings": [],
    }


def load_missing_check_registry(path: Path) -> dict[str, Any]:
    path = path.expanduser().resolve()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return {
            "status": "failed",
            "missing_check_registry_path": str(path),
            "recommended_key_count": 0,
            "recommended_keys": [],
            "findings": [str(error)],
        }
    if not isinstance(payload, dict):
        return {
            "status": "failed",
            "missing_check_registry_path": str(path),
            "recommended_key_count": 0,
            "recommended_keys": [],
            "findings": [f"missing-check registry must contain a JSON object: {path}"],
        }
    keys = payload.get("recommended_repair_template_keys")
    if not isinstance(keys, list):
        return {
            "status": "failed",
            "missing_check_registry_path": str(path),
            "recommended_key_count": 0,
            "recommended_keys": [],
            "findings": [f"missing-check registry must contain recommended_repair_template_keys list: {path}"],
        }
    normalized_keys = [str(key) for key in keys]
    findings: list[str] = []
    seen: set[str] = set()
    for key in normalized_keys:
        if not key.strip():
            findings.append("empty recommended repair template key")
        if key in seen:
            findings.append(f"duplicate recommended repair template key: {key}")
        seen.add(key)
    return {
        "status": "failed" if findings else "ok",
        "missing_check_registry_path": str(path),
        "recommended_key_count": len(normalized_keys),
        "recommended_keys": normalized_keys,
        "findings": findings,
    }


def validate_repair_templates(path: Path, registry_path: Path) -> dict[str, Any]:
    path = path.expanduser().resolve()
    registry_path = registry_path.expanduser().resolve()
    templates_payload = load_repair_templates(path)
    registry_payload = load_missing_check_registry(registry_path)
    if templates_payload["status"] != "ok":
        return {
            "status": "failed",
            "repair_templates_path": str(path),
            "missing_check_registry_path": str(registry_path),
            "template_count": 0,
            "findings": templates_payload["findings"],
            "warnings": [],
        }
    if registry_payload["status"] != "ok":
        return {
            "status": "failed",
            "repair_templates_path": str(path),
            "missing_check_registry_path": str(registry_path),
            "template_count": templates_payload["template_count"],
            "findings": registry_payload["findings"],
            "warnings": [],
        }
    templates = templates_payload["templates"]
    recommended_keys = set(registry_payload["recommended_keys"])
    findings: list[str] = []
    warnings: list[str] = []
    for key, value in sorted(templates.items()):
        if not key.strip():
            findings.append("empty template key")
        if not value.strip():
            findings.append(f"empty template for {key}")
        if value.strip() and "Template:" not in value:
            findings.append(f"template for {key} should start with or include 'Template:'")
        if key not in recommended_keys:
            warnings.append(f"unknown template key: {key}")
    for key in sorted(recommended_keys - set(templates)):
        warnings.append(f"missing recommended template key: {key}")
    return {
        "status": "failed" if findings else "ok",
        "repair_templates_path": str(path),
        "missing_check_registry_path": str(registry_path),
        "template_count": templates_payload["template_count"],
        "findings": findings,
        "warnings": warnings,
    }
