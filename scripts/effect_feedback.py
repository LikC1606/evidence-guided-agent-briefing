"""Compare requested values with fields explicitly present in a write receipt."""

import json


def _empty_fields(requested, returned, path=()):
    for key, requested_value in requested.items():
        if key not in returned:
            continue
        returned_value = returned[key]
        field = (*path, key)
        if isinstance(requested_value, dict) and isinstance(returned_value, dict):
            yield from _empty_fields(requested_value, returned_value, field)
        elif (isinstance(requested_value, str) and requested_value.strip()
              or type(requested_value) in (int, float)):
            if returned_value is None or isinstance(returned_value, str) and not returned_value.strip():
                yield field, requested_value, returned_value


class EffectFeedback:
    """Report an unconfirmed write effect once per operation and field."""

    def __init__(self):
        self.advised = set()

    def observe(self, operation, requested, returned, *, ref, input_label="request",
                context="", response_path=()):
        if not isinstance(requested, dict) or not isinstance(returned, dict):
            return None
        matches = [(field, sent, result) for field, sent, result in _empty_fields(requested, returned)
                   if (operation, field) not in self.advised]
        if not matches:
            return None
        fields = []
        for field, sent, result in matches[:2]:
            self.advised.add((operation, field))
            name = ".".join(field)[:80]
            response_name = ".".join((*response_path, *field))[:100]
            fields.append(f"{input_label}.{name} = {json.dumps(sent, ensure_ascii=False)[:100]}, "
                          f"receipt.{response_name} = {json.dumps(result)}")
        return (f"Write receipt {ref} returned empty values for fields supplied in the request. "
                + " | ".join(fields) + ". " + context
                + "Check the existing result and documented input before repeating the write.")
