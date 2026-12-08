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
    domains: tuple[str, ...] = ()        # Exa only: restrict results to these hosts (Exa has no site: operator)


# Brave rejects a query over 400 characters or 50 words (Brave Web Search API, parameter q).
BRAVE_MAX_CHARS, BRAVE_MAX_WORDS = 400, 50
_KEY_MAX_WORDS, _KEY_MAX_CHARS = 28, 240
_HOSTS_PER_QUERY = 5   # every ratified host is searched (2026-12-08; was the first 10 only)
# Health care claims arrive patient-framed ("The patient presents with ..."). Pages state medical facts,
# never this patient, so the framing words are dropped from the search text.
_FRAMING = {"the", "a", "an", "patient", "patients", "patient's", "presents", "presenting", "presentation",
            "with", "and", "of", "in", "on", "for", "to", "is", "are", "was", "were", "be", "been", "this",
            "that", "these", "those", "his", "her", "their", "he", "she", "they", "alongside", "all", "any",
            "such", "as", "by", "or", "which", "who", "has", "have", "had", "including", "findings",
            "consistent", "suggest", "suggests", "suggestive", "strongly", "highly", "significant", "features",
            "feature", "typical", "particularly", "potential", "possible", "concerning", "warrant", "warrants"}
_WORDS = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\-]*")


def search_text(text: str) -> str:
    """Key medical terms of a claim, in order, de-duplicated, within Brave's limits with room for site: groups."""
    out, seen = [], set()
    for w in _WORDS.findall(text):
        lw = w.lower()
        if lw in _FRAMING or lw in seen:
            continue
        seen.add(lw)
        if len(out) >= _KEY_MAX_WORDS or len(" ".join(out + [w])) > _KEY_MAX_CHARS:
            break
        out.append(w)
    return " ".join(out) or text[:_KEY_MAX_CHARS]


def _aimed(claim: Claim) -> list[PlannedQuery]:
    """v2.1 G4 (corrected 2026-12-08): the claim's key terms searched at the ratified hosts.
    Brave: site: groups of five hosts, the first hosts only (the set is ordered jurisdiction first, tier 1
    first), so a job never floods the Brave rate limit. Exa: one query with includeDomains for the whole set."""
    hosts = list((claim.source_set or {}).get("tier1") or []) + list((claim.source_set or {}).get("tier2") or [])
    key = search_text(claim.text)
    out = []
    for i in range(0, len(hosts), _HOSTS_PER_QUERY):
        group = " OR ".join(f"site:{h}" for h in hosts[i:i + _HOSTS_PER_QUERY])
        q = f"{key} ({group})"
        if len(q) <= BRAVE_MAX_CHARS and len(q.split()) <= BRAVE_MAX_WORDS:
            out.append(PlannedQuery(q, ("brave",), "sources"))
    if hosts:
        out.append(PlannedQuery(key, ("exa",), "sources", tuple(hosts)))
    return out


def plan(claim: Claim) -> list[PlannedQuery]:
    if claim.source_set:
        queries = [PlannedQuery(search_text(claim.text), ("brave", "exa"), "claim")] + _aimed(claim)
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
