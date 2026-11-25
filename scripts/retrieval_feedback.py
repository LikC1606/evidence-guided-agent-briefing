"""Surface when differently worded lookups reveal the same evidence."""


class RetrievalFeedback:
    def __init__(self):
        self.reset()
        self.reported = set()

    def reset(self):
        self.operation = None
        self.items = frozenset()
        self.queries = {}

    def observe(self, operation, query, items, *, ref):
        items = frozenset(items)
        query = " ".join(query.casefold().split())
        if not items or not query:
            self.reset()
            return None
        if self.operation != operation or self.items != items:
            self.operation, self.items, self.queries = operation, items, {}
        self.queries.setdefault(query, ref)
        signature = (operation, items)
        if len(self.queries) < 3 or signature in self.reported:
            return None
        self.reported.add(signature)
        refs = ", ".join(self.queries.values())
        return (f"Search receipts {refs} returned the same {len(items)} candidates despite changed queries. "
                "If these do not cover the remaining evidence you need, try a lookup naming the source "
                "and the specific information to read, or use a different available source.")
