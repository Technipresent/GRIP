"""Health care claims as SYNC really sends them (TechniRx run 3, 2026-12-08): long, patient-framed
sentences whose subject is the patient. Before the fix every one came back "No evidence it exists"."""
from grip.contracts import Claim
from grip.planner import plan, BRAVE_MAX_CHARS, BRAVE_MAX_WORDS
from grip.search import best_quote

SET = {"tier1": ["canada.ca", "cancer.gov", "nih.gov", "cdc.gov", "fda.gov", "who.int", "ahrq.gov"],
       "tier2": ["cmaj.ca", "nejm.org", "aafp.org", "bmj.com", "jamanetwork.com"],
       "not_admissible": ["wikipedia.org"], "preprint": ["medrxiv.org"]}

REAL = ("The patient presents with persistent nocturnal low back pain, unintended weight loss, and fatigue, "
        "alongside laboratory findings of anemia, elevated corrected calcium, elevated total protein with low "
        "albumin, and an elevated erythrocyte sedimentation rate, all consistent with features of Multiple Myeloma.")
TEST_CLAIM = ("Serum protein electrophoresis with immunofixation and serum free light chains assay are critical "
              "for diagnosing or ruling out Multiple Myeloma by identifying monoclonal proteins.")
PAGE = ("Multiple myeloma is a cancer of plasma cells. Common features include hypercalcemia, renal "
        "insufficiency, anemia and bone lesions, often with bone pain and fatigue. Patients may have an elevated "
        "erythrocyte sedimentation rate and high total protein. Serum protein electrophoresis, immunofixation and "
        "the serum free light chain assay identify the monoclonal protein used to diagnose myeloma.")


def _claim(text, subject):
    return Claim(id="c", text=text, subject=subject, source_set=SET)


def test_every_brave_query_fits_brave_limits():
    for text, subj in ((REAL, "The patient"), (TEST_CLAIM, "Serum protein electrophoresis")):
        for q in plan(_claim(text, subj)):
            if "brave" in q.providers:
                assert len(q.text) <= BRAVE_MAX_CHARS, q.text
                assert len(q.text.split()) <= BRAVE_MAX_WORDS, q.text


def test_exa_gets_domains_not_site_operators():
    aimed = [q for q in plan(_claim(REAL, "The patient")) if q.purpose == "sources"]
    exa = [q for q in aimed if q.providers == ("exa",)]
    assert exa and all("site:" not in q.text and q.domains for q in exa)
    brave = [q for q in aimed if q.providers == ("brave",)]
    assert brave and all("site:" in q.text and not q.domains for q in brave)


def test_search_text_drops_patient_framing_keeps_medical_terms():
    main = [q for q in plan(_claim(REAL, "The patient")) if q.purpose == "claim"][0]
    low = main.text.lower()
    assert "patient" not in low and "presents" not in low
    for term in ("myeloma", "calcium", "anemia", "albumin"):
        assert term in low


def test_patient_subject_does_not_block_a_textbook_page():
    assert best_quote(_claim(REAL, "The patient"), PAGE) is not None
    assert best_quote(_claim(REAL, "patient presents"), PAGE) is not None


def test_plural_and_singular_match_for_health():
    c = _claim("Patients with multiple myeloma have monoclonal proteins.", "Multiple myeloma")
    assert best_quote(c, PAGE) is not None


def test_unrelated_page_still_gives_no_quote():
    page = "Gout is an inflammatory arthritis caused by urate crystals. It affects the big toe."
    assert best_quote(_claim(REAL, "The patient"), page) is None


def test_non_health_claims_unchanged():
    c = Claim(id="c", text="Aspirin thins blood", subject="Aspirin")
    main = [q for q in plan(c) if q.purpose == "claim"][0]
    assert main.text == "Aspirin thins blood" and main.domains == ()
