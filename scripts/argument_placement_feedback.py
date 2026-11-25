"""Connect an explicit missing field with that field in another input location."""

from collections.abc import Mapping


class ArgumentPlacementFeedback:
    def __init__(self):
        self.reported = set()

    def observe(self, operation, *, field, expected, supplied, ref):
        """Compare a declared destination and other field mappings in the rejected call."""
        matches = [(location, values[field]) for location, values in supplied.items()
                   if location != expected and isinstance(values, Mapping) and field in values]
        if len(matches) != 1:
            return None
        location, value = matches[0]
        if value is None or (isinstance(value, (str, list, dict)) and not value):
            return None
        signature = (operation, field, expected, location)
        if signature in self.reported:
            return None
        self.reported.add(signature)
        return (f"Tool receipt {ref} reports {field!r} missing from {expected}. "
                f"The rejected call supplied {field!r} in {location}. "
                f"If retrying this operation, consider using that value in {expected}.")
