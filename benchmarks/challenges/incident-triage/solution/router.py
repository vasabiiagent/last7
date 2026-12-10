"""Queue routing for incoming events."""


def route(event):
    """Destination queue for one event dict (tenant, region, tier, kind, attempts, payload_kb)."""
    if event["kind"] == "retry" and event["attempts"] >= 3:
        return "dead-letter"
    if event["kind"] == "audit" and event["region"].startswith("eu-"):
        return "eu-audit"
    if event["tier"] == "gold":
        return "bulk" if event["payload_kb"] >= 200 else "priority"
    return "standard"
