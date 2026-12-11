"""Search and read: parallel search across providers, merged evidence with exact quotes."""
import asyncio
import re
from dataclasses import dataclass
from urllib.parse import urlparse

from grip.contracts import Claim
from grip.planner import PlannedQuery
from grip.reader import split_sentences

EXCLUDED_DOMAINS = ("reddit.com", "quora.com", "facebook.com", "x.com", "twitter.com", "tiktok.com",
                    "pinterest.com", "instagram.com", "stackexchange.com", "answers.yahoo.com")
STOPWORDS = {"the", "and", "for", "are", "was", "were", "with", "that", "this", "from", "has", "have",
             "had", "its", "into", "than", "then", "when", "who", "what", "which", "will", "can", "not",
             "but", "all", "any", "been", "being", "their", "there", "they", "them", "his", "her", "our"}
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Evidence:
    url: str
    domain: str
    providers: tuple[str, ...]
    quote: str
    passage: str
    relevance: int = 0
    alternates: tuple[tuple[str, str], ...] = ()   # other (quote, passage) candidates on the same page


@dataclass(frozen=True)
class SearchOutcome:
    evidence: tuple[Evidence, ...]
    total_hits: int
    failed_providers: tuple[str, ...]
    providers_tried: int
    lead_status: tuple[tuple[str, str], ...] = ()   # v2.3: (cited url, read | unreadable | no_matching_passage | excluded)


def domain_of(url: str) -> str:
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith("www.") else d


def _excluded(domain: str, source_set: dict | None = None) -> bool:
    hosts = EXCLUDED_DOMAINS + tuple((source_set or {}).get("not_admissible") or ())   # v2.1 G3
    return any(domain == x or domain.endswith("." + x) for x in hosts)


def tokens(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) >= 3 and w not in STOPWORDS}


# Health care (source set present): the patient is never named on a medical page, and medical pages say
# "patients" where a claim says "patient". These words never anchor a health claim's subject.
_GENERIC_SUBJECT = {"patient", "patients", "person", "people", "man", "woman", "male", "female", "year", "years",
                    "old", "age", "aged", "adult", "case", "presents", "presenting", "presentation"}


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def best_quote(claim: Claim, page: str) -> tuple[str, str, int] | None:
    if claim.source_set:
        return _best_quote_health(claim, page)
    subject = tokens(claim.subject)
    page_tokens = tokens(page)
    if not subject or not subject <= page_tokens:
        return None
    wanted = tokens(claim.text)
    specific = wanted - subject
    sentences = split_sentences(page)
    best, best_score = None, 1
    for i, s in enumerate(sentences):
        st = tokens(s)
        if not st & subject or (specific and not st & specific):
            continue
        score = len(st & wanted)
        if score > best_score:
            best, best_score = i, score
    if best is None:
        return None
    passage = " ".join(sentences[max(0, best - 1): best + 2])
    return sentences[best], passage, best_score


# 2026-12-08 (TechniRx run 9): pages write symptoms in plain words ("excessive thirst", "frequent urination") where
# claims use the medical term, so the sentence that states the fact was never chosen and scored near zero.
_MEDICAL_PLAIN = {
    "polydipsia": {"thirst", "thirsty"}, "polyuria": {"urination", "urinate", "urine"},
    "nocturia": {"urination", "urinate", "urine", "night"}, "hypercalcemia": {"calcium"},
    "hypercalcaemia": {"calcium"}, "hypocalcemia": {"calcium"}, "anaemia": {"anemia"}, "anemia": {"anaemia"},
    "haemoglobin": {"hemoglobin"}, "hemoglobin": {"haemoglobin"}, "renal": {"kidney", "kidneys"},
    "kidney": {"renal"}, "lytic": {"lesion", "lesions"}, "sign": {"symptom", "symptoms"},
    "symptom": {"sign", "signs"}, "nephropathy": {"kidney"}, "dyspnea": {"breath"}, "pyrexia": {"fever"},
}
def _expand(words: set[str]) -> set[str]:
    out = set(words)
    for w in words:
        out |= {_stem(x) for x in _MEDICAL_PLAIN.get(w, ())}
    return out


# Linking words that every medical sentence uses; they never show that a passage is about this claim.
_LINK_WORDS = {_stem(w) for w in ("cause", "causes", "caused", "feature", "features", "common", "commonly", "typical",
                                  "typically", "classic", "associated", "indicate", "indicates", "may", "often",
                                  "usually", "result", "results", "lead", "leads", "including", "such")}


def page_candidates(claim: Claim, page: str) -> list[tuple[str, str, int]]:
    """Every window on the page that could state the claim, for the checkers to judge: each sentence with the one
    before and after it. Every page is read and every window looked at; a window goes to the checkers when it names
    the subject (or its plain-word form) and at least half of the claim's own terms (each term or its plain-word form).
    2026-12-08 (TechniRx run 11): scoring every window that shared one word sent thousands of passages to the
    checkers and no claim finished; a window without most of the claim's terms cannot state the claim."""
    st_ = lambda text: {_stem(w) for w in tokens(text)}
    generic = {_stem(w) for w in _GENERIC_SUBJECT} if claim.source_set else set()
    subject = st_(claim.subject) - generic
    page_tokens = st_(page)
    if subject and not all(w in page_tokens or _expand({w}) & page_tokens for w in subject):
        return []
    subj_x = _expand(subject)
    terms = [w for w in st_(claim.text) - generic - subject - _LINK_WORDS]
    need = max(1, (len(terms) + 1) // 2)
    sentences = split_sentences(page)
    out, seen = [], set()
    for i in range(len(sentences)):
        passage = " ".join(sentences[max(0, i - 1): i + 2])
        if passage in seen:
            continue
        pw, sw = st_(passage), st_(sentences[i])
        cover = lambda ws: sum(1 for w in terms if w in ws or _expand({w}) & ws)
        if subject and not pw & subj_x:
            continue
        if terms and not cover(sw):
            continue                                  # the quoted sentence itself must carry a term of the claim
        hit = cover(pw)
        if terms and hit < need:
            continue
        if not subject and hit < 3:
            continue
        seen.add(passage)
        out.append((sentences[i], passage, cover(sw) * 100 + hit))
    out.sort(key=lambda t: -t[2])
    return out


def _best_quote_health(claim: Claim, page: str) -> tuple[str, str, int] | None:
    """Same quote rule as best_quote, with plural-insensitive matching and the patient words removed from the
    subject. If nothing of the subject remains, the sentence must share at least three of the claim's terms."""
    st_ = lambda text: {_stem(w) for w in tokens(text)}
    subject = st_(claim.subject) - {_stem(w) for w in _GENERIC_SUBJECT}
    page_tokens = st_(page)
    if subject and not subject <= page_tokens:
        return None
    wanted = st_(claim.text) - {_stem(w) for w in _GENERIC_SUBJECT}
    specific = wanted - subject
    need = 2 if subject else 3
    sentences = split_sentences(page)
    best, best_score = None, need - 1
    for i, s in enumerate(sentences):
        sw = st_(s)
        if subject and not sw & subject:
            continue
        if specific and not sw & specific:
            continue
        score = len(sw & wanted)
        if score > best_score:
            best, best_score = i, score
    if best is None:
        return None
    passage = " ".join(sentences[max(0, best - 1): best + 2])
    return sentences[best], passage, best_score


async def gather(claim: Claim, planned: list[PlannedQuery], providers: dict, reader) -> SearchOutcome:
    jobs = [(name, q.text, q.domains) for q in planned for name in q.providers if name in providers]
    results = await asyncio.gather(*(providers[n].search(t, domains=d) if d else providers[n].search(t)
                                     for n, t, d in jobs), return_exceptions=True)

    failed, url_providers, total = set(), {}, 0
    for (name, _, _d), res in zip(jobs, results):
        if isinstance(res, BaseException):
            failed.add(name)
            continue
        for hit in res:
            total += 1
            url_providers.setdefault(hit.url, set()).add(hit.provider)

    # v2.3 (SYNC-COMPLETENESS-SPEC C3): cited pages are read first, as leads, and judged like any other page.
    leads = [u for u in dict.fromkeys(getattr(claim, "leads", None) or []) if u.lower().startswith(("http://", "https://"))]
    lead_status: dict[str, str] = {}
    for u in leads:
        if _excluded(domain_of(u), claim.source_set):
            lead_status[u] = "excluded"
        else:
            url_providers.setdefault(u, set()).add("cited")
            total += 1
    lead_set = set(leads)
    urls = sorted((u for u in url_providers if not _excluded(domain_of(u), claim.source_set)),
                  key=lambda u: (u not in lead_set, u))
    pages = await asyncio.gather(*(reader.read(u) for u in urls), return_exceptions=True)

    by_domain: dict[str, Evidence] = {}
    for url, page in zip(urls, pages):
        if isinstance(page, BaseException):
            if url in lead_set:
                lead_status[url] = "unreadable"
            continue
        dom = domain_of(url)
        if dom in by_domain:
            if url in lead_set:
                lead_status[url] = "no_matching_passage" if not page_candidates(claim, page) else "read"
            continue
        cands = page_candidates(claim, page)
        if url in lead_set:
            lead_status[url] = "read" if cands else "no_matching_passage"
        if cands:
            by_domain[dom] = Evidence(url=url, domain=dom, providers=tuple(sorted(url_providers[url])),
                                      quote=cands[0][0], passage=cands[0][1], relevance=cands[0][2],
                                      alternates=tuple((q, p) for q, p, _ in cands[1:]))

    evidence = tuple(sorted(by_domain.values(), key=lambda e: e.url))   # every page read, no cap
    tried = len({n for n, _, _d in jobs})
    return SearchOutcome(evidence=evidence, total_hits=total, failed_providers=tuple(sorted(failed)),
                         providers_tried=tried, lead_status=tuple((u, lead_status.get(u, "unreadable")) for u in leads))
