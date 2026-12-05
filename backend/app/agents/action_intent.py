"""Conservative approval selection; tool permissions remain authoritative."""
import re

_CLAUSES=re.compile(r'[.!?;\n]+|\b(?:but|however|then|and|instead|also)\b',re.IGNORECASE)
_NEGATED=re.compile(r"^\s*(?:please\s+)?(?:do\s+not|don't|never|without)\b",re.IGNORECASE)
_ACTION=re.compile(
    r'\bdelete\b|\b(?:send|deliver)\s+(?:(?:an?|any|the|these|those|real)\s+)*(?:emails?|messages?|whatsapp)\b'
    r'|\b(?:update|modify|change|delete|remove|create|resolve|refund|cancel)\b.{0,60}\b(?:crm|records?|leads?|tickets?|orders?|customers?|payments?)\b'
    r'|\b(?:issue|process)\s+(?:(?:an?|the|any)\s+)*refund\b',re.IGNORECASE)


def requests_mutation(message: str) -> bool:
    # Negation applies to a leading prohibition and its OR alternatives.
    # A separate positive clause still requires approval. This selector never
    # authorizes a tool or overrides the executor's mutation restrictions.
    return any(_ACTION.search(clause) and not _NEGATED.match(clause)
               for clause in _CLAUSES.split(message))
