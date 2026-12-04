def route_intent(message: str) -> str:
    text=message.lower()
    # Specialist routing requires a concrete business signal. Broad terms such
    # as "help" occur naturally in introductions and capability questions.
    if any(x in text for x in ["lead", "prospect", "sales", "crm", "outreach", "demo", "pipeline", "revenue"]):
        return "sales"
    if any(x in text for x in ["support ticket", "customer issue", "customer complaint", "refund", "complaint", "billing issue", "outage", "bug", "incident"]):
        return "support"
    return "supervisor"
