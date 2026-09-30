RELIABILITY = {
    "wayback_first_seen": "high",
    "commoncrawl_first_seen": "high",
    "page_claimed_date": "medium",
    "provider_date": "medium",
    "http_last_modified": "low",
}


def earliest_evidence(evidences):
    valid = [item for item in evidences if getattr(item, "timestamp", None)]
    return min(valid, key=lambda item: item.timestamp) if valid else None


def reliability_for(kind: str) -> str:
    return RELIABILITY.get(kind, "low")
