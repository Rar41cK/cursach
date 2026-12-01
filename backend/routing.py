QUEUES = {
    "network": "network",
    "access": "identity",
    "software": "applications",
    "other": "general",
}


def classify(category: str, impact: str) -> tuple[str, str]:
    if category == "software" and impact == "department":
        return "major_incidents", "high"
    return QUEUES[category], "high" if impact == "department" else "normal"
