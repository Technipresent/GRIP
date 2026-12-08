"""Request intake: plans the searches for one claim and routes each to providers."""
import re
from dataclasses import dataclass

from grip.contracts import Claim

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


@dataclass(frozen=True)
class PlannedQuery:
    text: str
    providers: tuple[str, ...]
    purpose: str


def _aimed(claim: Claim) -> list[PlannedQuery]:
    """v2.1 G4: the claim searched at the ratified tier hosts, five hosts to a query, on both providers."""
    hosts = list((claim.source_set or {}).get("tier1") or []) + list((claim.source_set or {}).get("tier2") or [])
    out = []
    for i in range(0, len(hosts), 5):
        group = " OR ".join(f"site:{h}" for h in hosts[i:i + 5])
        out.append(PlannedQuery(f"{claim.text} ({group})", ("brave", "exa"), "sources"))
    return out


def plan(claim: Claim) -> list[PlannedQuery]:
    if claim.source_set:
        queries = [PlannedQuery(claim.text, ("brave", "exa"), "claim")] + _aimed(claim)
        numbers = [n.replace(",", "") for n in _NUMBER.findall(claim.text)]
        if numbers:
            quoted = " ".join(f'"{n}"' for n in numbers)
            queries.append(PlannedQuery(f"{claim.subject} {quoted}", ("brave",), "exact"))
        return queries
    queries = [
        PlannedQuery(claim.text, ("brave", "exa"), "claim"),
        PlannedQuery(f"{claim.subject} earlier case before", ("exa",), "earlier"),
        PlannedQuery(f"alternatives to {claim.subject}", ("exa",), "alternatives"),
    ]
    numbers = [n.replace(",", "") for n in _NUMBER.findall(claim.text)]
    if numbers:
        quoted = " ".join(f'"{n}"' for n in numbers)
        queries.append(PlannedQuery(f"{claim.subject} {quoted}", ("brave",), "exact"))
    return queries
