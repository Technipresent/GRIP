"""GRIP-HEALTH-SOURCE-SET-SPEC v2.1: G1-G6."""
from grip.contracts import Claim, Verdict
from grip.meaning import PairResult, PairVerdict
from grip.planner import plan
from grip.rules import authority_weight, decide
from grip.search import Evidence, SearchOutcome, _excluded

S = PairVerdict.SUPPORTS
SET = {"tier1": ["cdc.gov", "canada.ca", "nice.org.uk"], "tier2": ["cmaj.ca", "nejm.org"],
       "not_admissible": ["wikipedia.org", "webmd.com"], "preprint": ["medrxiv.org"]}


def ev(url, quote):
    return Evidence(url=url, domain=url.split("/")[2], providers=("brave",), quote=quote, passage=quote)


def out(evs):
    return SearchOutcome(evidence=tuple(evs), total_hits=5, failed_providers=(), providers_tried=2)


def pr():
    return PairResult(verdict=S, scores=(), errors=())


MYE = "Multiple myeloma is diagnosed by monoclonal protein, hypercalcaemia and renal impairment."


def claim(**kw):
    return Claim(id="c", text=MYE, subject="Multiple myeloma", **kw)


def test_G1_G2_tier_weights_come_from_the_source_set():
    assert authority_weight("www.nice.org.uk", SET) == 3 and authority_weight("cmaj.ca", SET) == 2
    assert authority_weight("example.org", SET) == 1


def test_G2_one_tier1_source_corroborates():
    e = ev("https://nice.org.uk/x", MYE)
    d = decide(claim(source_set=SET), out([e]), [(e, pr())])
    assert d.verdict is Verdict.SUPPORTED


def test_G6_without_a_source_set_the_same_evidence_is_not_corroborated():
    e = ev("https://nice.org.uk/x", MYE)
    d = decide(claim(), out([e]), [(e, pr())])
    assert d.verdict is Verdict.DISPUTED and d.rule == "single-owner-support"


def test_G3_not_admissible_hosts_are_never_evidence():
    assert _excluded("en.wikipedia.org", SET) and _excluded("webmd.com", SET)
    assert not _excluded("en.wikipedia.org", None)


def test_G4_queries_are_aimed_at_the_tier_hosts():
    q = plan(claim(source_set=SET))
    aimed = [p for p in q if p.purpose == "sources"]
    # Corrected 2026-12-08: Brave gets site: groups; Exa has no site: operator, so it gets includeDomains.
    assert aimed and all(("site:" in p.text) if p.providers == ("brave",) else (p.domains and "site:" not in p.text)
                         for p in aimed)
    assert {p for a in aimed for p in a.providers} == {"brave", "exa"}
    assert not [p for p in q if p.purpose in ("earlier", "alternatives")]
    assert [p for p in plan(claim()) if p.purpose == "earlier"]          # unchanged without a set


def test_G5_guideline_wording_is_checkable_with_a_source_set():
    text = "Serum free light chain assay should be ordered when myeloma is suspected."
    cl = Claim(id="c", text=text, subject="Serum free light chain assay", source_set=SET)
    e1, e2 = ev("https://nice.org.uk/a", text), ev("https://cdc.gov/b", text)
    d = decide(cl, out([e1, e2]), [(e1, pr()), (e2, pr())])
    assert d.verdict is Verdict.SUPPORTED
    plain = Claim(id="c", text=text, subject="Serum free light chain assay")
    assert decide(plain, out([e1, e2]), [(e1, pr()), (e2, pr())]).rule == "opinion-not-checkable"
