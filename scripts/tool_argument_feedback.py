"""Point an actor to the argument identified by an observed JSON parsing failure."""

import json


def _encode_unescaped_controls(document):
    def unique_object(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError("Duplicate keys")
        return values

    try:
        value = json.loads(document, strict=False, object_pairs_hook=unique_object)
        if isinstance(value, dict):
            encoded = json.dumps(value, ensure_ascii=True, allow_nan=False)
            if len(encoded) <= 1600:
                return encoded
    except ValueError:
        pass
    return None


def json_argument_advice(document, error, *, ref, argument=None, include_candidate=False):
    """Emit a location only if the host's parser error matches this exact input."""
    if not isinstance(document, str) or not document:
        return None
    try:
        json.loads(document)
    except json.JSONDecodeError as exc:
        if error not in (str(exc), f"Invalid JSON: {exc}"):
            return None
        excerpt = json.dumps(document[max(0, exc.pos - 20):exc.pos + 20], ensure_ascii=False)
        field = f"argument {argument!r}" if argument else "the tool arguments"
        form = "an object encoded as a JSON string" if argument else "a JSON object"
        detail = " Escape any line breaks inside quoted values." if exc.msg.startswith("Invalid control") else ""
        note = (f"Tool receipt {ref}: {field} failed JSON parsing at line {exc.lineno}, "
                f"column {exc.colno}, near {excerpt}. If you retry, send {form} and keep "
                f"the intended values.{detail}")
        if include_candidate and detail and (candidate := _encode_unescaped_controls(document)):
            note += "\nSame values with JSON escaping applied: " + candidate
        return note
    return None


def rejected_json_envelope(content, *, ref, include_candidate=False):
    """Report a rejected text-form call when its entire envelope is present."""
    if not isinstance(content, str):
        return None
    text = content.strip()
    opening, closing = "<tool_call>", "</tool_call>"
    if not text.startswith(opening) or not text.endswith(closing):
        return None
    document = text[len(opening):-len(closing)].strip()
    if not document or closing in document:
        return None
    try:
        json.loads(document)
    except json.JSONDecodeError as exc:
        if advice := json_argument_advice(document, str(exc), ref=ref, include_candidate=include_candidate):
            return "The last tool call did not execute. " + advice
    return None
