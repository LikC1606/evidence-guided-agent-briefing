"""Surface explicit host reports that a capability's prerequisite is absent."""


class CapabilityFeedback:
    def __init__(self):
        self.advised = set()

    def observe(self, capability, *, ref, reason):
        if capability in self.advised:
            return None
        self.advised.add(capability)
        return (f"Tool receipt {ref} reports that {capability} is unavailable: {reason}. "
                "Before retrying, check whether an available source or tool can serve the same purpose. "
                "If this capability is required, identify the missing prerequisite.")
