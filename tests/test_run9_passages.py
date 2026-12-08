"""TechniRx run 9 (2026-12-08): plain-word synonyms find the stating sentence; the checkers choose among windows."""
from grip.contracts import Claim, Verdict
from grip.engine import Engine
from grip.meaning import Thresholds
from grip.search import page_candidates
from tests.fakes import FakeChecker, FakeProvider, FakeReader

SS = {"tier1": ["clevelandclinic.org", "merckmanuals.com"], "tier2": [], "not_admissible": []}
CL = Claim(id="h", text="Hypercalcemia causes polydipsia.", subject="hypercalcemia", source_set=SS)
PAGE = ("Hypercalcemia is a high level of calcium in the blood. Hypercalcemia is treated in hospital when severe. "
        "Many people with mild hypercalcemia have no symptoms at all and need only monitoring. "
        "The parathyroid glands control calcium. Bones store calcium. Doctors check calcium often. "
        "Symptoms of hypercalcemia include excessive thirst and frequent urination.")


def test_plain_word_sentence_is_a_candidate():
    quotes = [q for q, _, _ in page_candidates(CL, PAGE)]
    assert any("excessive thirst" in q for q in quotes)


async def test_checkers_pick_the_stating_window():
    providers = {"brave": FakeProvider("brave", {"hypercalcemia": ["https://my.clevelandclinic.org/a"]}),
                 "exa": FakeProvider("exa", {"hypercalcemia": ["https://www.merckmanuals.com/b"]})}
    reader = FakeReader({"https://my.clevelandclinic.org/a": PAGE, "https://www.merckmanuals.com/b": PAGE})
    checkers = [FakeChecker("hhem", {"excessive thirst": 0.95}, default=0.05),
                FakeChecker("minicheck", {"excessive thirst": 0.93}, default=0.05)]
    r = await Engine(providers, reader, checkers, Thresholds(0.8, 0.2)).ground_claim(CL)
    assert r.verdict is Verdict.SUPPORTED
    assert all("excessive thirst" in q.text for q in r.quotes)


def test_window_needs_most_of_the_claims_terms():
    """TechniRx run 11: windows sharing one word swamped the checkers; they cannot state the claim."""
    c = Claim(id="r", text="Hypercalcemia causes renal impairment through nephrogenic diabetes insipidus.",
              subject="hypercalcemia", source_set=SS)
    page = ("Hypercalcemia is common in hospital. Hypercalcemia can cause renal impairment through nephrogenic "
            "diabetes insipidus. Hypercalcemia treatment uses fluids.")
    quotes = [q for q, _, _ in page_candidates(c, page)]
    assert quotes[0].startswith("Hypercalcemia can cause renal impairment")
    assert all("fluids" not in q for q in quotes)
