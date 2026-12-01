QUEUES = {
    "network": "network",
    "access": "identity",
    "software": "applications",
    "other": "general",
}


def classify(category: str, impact: str) -> tuple[str, str]:
    return QUEUES[category], "high" if impact == "department" else "normal"
