"""Interpret tool-call text from the model, never from a tool response."""

import json
from typing import Any


def unparsed_tool_call(
    content: str, tools: list[dict[str, Any]], *, call_id: str, allow_flat_arguments: bool = False,
    allow_literal_controls: bool = False,
) -> dict[str, Any] | None:
    tag = "<tool_call>"
    text = content.lstrip()
    if not text.startswith(tag):
        return None
    body = text[len(tag):].lstrip()
    try:
        call, _ = json.JSONDecoder().raw_decode(body)
    except json.JSONDecodeError:
        if not allow_literal_controls:
            return None
        try:
            call, end = json.JSONDecoder(strict=False).raw_decode(body)
        except (ValueError, RecursionError):
            return None
        if body[end:].strip() != "</tool_call>":
            return None
    except RecursionError:
        return None
    if not isinstance(call, dict):
        return None
    name = call.get("name")
    if set(call) == {"name", "arguments"}:
        args = call["arguments"]
    elif allow_flat_arguments and "arguments" not in call:
        args = {key: value for key, value in call.items() if key != "name"}
    else:
        return None
    if not isinstance(name, str) or not isinstance(args, dict):
        return None
    schema = next((t["function"] for t in tools if t["function"]["name"] == name), None)
    if schema is None:
        return None
    parameters = schema.get("parameters") or {}
    properties = parameters.get("properties") or {}
    if set(parameters.get("required") or ()) - args.keys() or args.keys() - properties.keys():
        return None
    types = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}
    for key, value in args.items():
        expected = types.get(properties[key].get("type"))
        if expected is not None and value is not None:
            if not isinstance(value, expected) or isinstance(value, bool) and expected != bool:
                return None
        if value is None and key in (parameters.get("required") or ()):
            return None
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args, sort_keys=True, ensure_ascii=False)},
    }
