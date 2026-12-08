"""TechniRx run 6 (2026-12-08): denial must be entailed, near-certain second owner corroborates, copular any word."""
from grip.contracts import Claim, Verdict
from grip.engine import Engine
from grip.meaning import PairResult, PairVerdict, Score, Thresholds
from grip.rules import copular_match, decide
from grip.search import Evidence, SearchOutcome
from tests.fakes import FakeProvider, FakeReader

DENY = "Intro. Aspirin does not reduce fever in adults. End."
OTHER = "Intro. Aspirin is not included in the cough syrup category. End."


class NegationChecker:
    """Low on the plain claim for both pages; supports the negated claim only for the real denial."""
    def __init__(self, name): self.name = name
    async def score(self, claim, passage):
        if claim.startswith("It is not true that"):
            return 0.95 if "does not reduce fever" in passage else 0.05
        return 0.05


def _engine(page):
    providers = {"brave": FakeProvider("brave", {"aspirin": ["https://nih.gov/a"]}),
                 "exa": FakeProvider("exa", {"aspirin": ["https://who.int/b"]})}
    reader = FakeReader({"https://nih.gov/a": page, "https://who.int/b": page})
    return Engine(providers, reader, [NegationChecker("hhem"), NegationChecker("minicheck")], Thresholds(0.8, 0.2))


CL = Claim(id="c", text="Aspirin reduces fever in adults", subject="Aspirin")


async def test_entailed_denial_contradicts():
    r = await _engine(DENY).ground_claim(CL)
    assert r.verdict is Verdict.CONTRADICTED


async def test_unrelated_negation_never_contradicts():
    r = await _engine(OTHER).ground_claim(CL)
    assert r.verdict is not Verdict.CONTRADICTED


def _ev(url, q):
    return Evidence(url=url, domain=url.split("/")[2], providers=("brave",), quote=q, passage=q)


def _pr(a, b):
    v = PairVerdict.SUPPORTS if a >= 0.8 and b >= 0.8 else PairVerdict.UNCERTAIN
    return PairResult(v, (Score("hhem", a), Score("minicheck", b)))


def test_near_certain_second_owner_corroborates():
    c = Claim(id="c", text="Light chain deposition causes renal impairment in multiple myeloma.", subject="light chain deposition")
    q = "Light chain deposition causes renal impairment in multiple myeloma patients."
    a, b = _ev("https://chinamyeloma.org/x", q), _ev("https://www.myeloma.org/y", q)
    out = SearchOutcome(evidence=(a, b), total_hits=2, providers_tried=1, failed_providers=())
    d = decide(c, out, [(a, _pr(0.95, 0.98)), (b, _pr(0.61, 0.975))])
    assert d.verdict is Verdict.SUPPORTED


def test_weak_second_owner_does_not_corroborate():
    c = Claim(id="c", text="Light chain deposition causes renal impairment in multiple myeloma.", subject="light chain deposition")
    q = "Light chain deposition causes renal impairment in multiple myeloma patients."
    a, b = _ev("https://chinamyeloma.org/x", q), _ev("https://www.myeloma.org/y", q)
    out = SearchOutcome(evidence=(a, b), total_hits=2, providers_tried=1, failed_providers=())
    d = decide(c, out, [(a, _pr(0.95, 0.98)), (b, _pr(0.85, 0.17))])
    assert d.rule == "single-owner-support"


def test_copular_accepts_any_predicate_word():
    c = Claim(id="c", text="Free kappa and lambda light chains are markers for monoclonal gammopathies.", subject="free light chains")
    assert copular_match(c, "Serum free light chains are sensitive indicators of monoclonal gammopathies.")
    assert not copular_match(c, "Monoclonal gammopathies are diseases of plasma cells.")


def test_short_forms_anchor_the_subject():
    from grip.rules import anchored
    uti = Claim(id="u", text="Urinary tract infection can present with nocturia.", subject="urinary tract infection")
    assert anchored(uti, "UTIs often cause frequent urination at night.")
    mp = Claim(id="m", text="Monoclonal proteins are a hallmark of multiple myeloma.", subject="monoclonal proteins")
    assert anchored(mp, "An M-protein is found in most patients with multiple myeloma.")
    assert not anchored(uti, "Kidney stones cause pain.")
    assert not anchored(uti, "The utility of imaging is limited.")


def test_copular_accepts_short_form_subject():
    mp = Claim(id="m", text="Monoclonal proteins are a hallmark of multiple myeloma.", subject="monoclonal proteins")
    assert copular_match(mp, "An M-protein is the hallmark of multiple myeloma.")
