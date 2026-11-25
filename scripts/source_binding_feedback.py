"""Recover a read location from current task evidence."""


class SourceBindings:
    def __init__(self):
        self.locations = {}

    def remember(self, identity, location, *, ref):
        self.locations.setdefault(identity, {})[location] = ref

    def clear(self):
        self.locations.clear()

    def resolve(self, identity, attempted):
        candidates = self.locations.get(identity, {})
        if len(candidates) != 1 or attempted in candidates:
            return None
        return next(iter(candidates.items()))
