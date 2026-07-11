#!/usr/bin/env python3
"""Normalize model runtime metadata emitted as JSON or JSONL."""

from __future__ import annotations

import json
from typing import Any, Iterable


USAGE_KEYS = {"usage", "token_usage", "ai_usage", "total_token_usage"}


def _payloads(text: str) -> list[Any]:
    payloads: list[Any] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            payloads.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    if payloads:
        return payloads
    try:
        return [json.loads(text)]
    except json.JSONDecodeError:
        return []


def _usage_records(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in USAGE_KEYS and isinstance(child, dict):
                yield child
            else:
                yield from _usage_records(child)
    elif isinstance(value, list):
        for child in value:
            yield from _usage_records(child)


def extract_token_usage(text: str) -> dict[str, int]:
    """Return the last complete input/output token record without summing duplicates."""
    if not isinstance(text, str):
        raise TypeError("runtime metadata text must be a string")
    normalized: list[dict[str, int]] = []
    for payload in _payloads(text):
        for record in _usage_records(payload):
            input_tokens = record.get("input_tokens")
            output_tokens = record.get("output_tokens")
            if (
                type(input_tokens) is int
                and input_tokens >= 0
                and type(output_tokens) is int
                and output_tokens >= 0
            ):
                normalized.append(
                    {"input_tokens": input_tokens, "output_tokens": output_tokens}
                )
    return normalized[-1] if normalized else {}
