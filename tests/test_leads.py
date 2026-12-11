"""SYNC-COMPLETENESS-SPEC v1.0 Part C: pages the crew cited are read first, as leads, and earn nothing unread."""
from grip.contracts import Claim, GroundRequest
from grip.planner import plan
from grip.search import gather
from tests.fakes import FakeProvider, FakeReader

PAGE = "Unrelated intro. Aspirin reduces fever in adults when taken correctly. Other text."


def _claim(leads):
    return Claim(id="c", text="Aspirin reduces fever in adults", subject="Aspirin", leads=leads)


async def test_cited_page_is_read_and_becomes_evidence():
    out = await gather(_claim(["https://nih.gov/a"]), plan(_claim([])), {"brave": FakeProvider("brave"),
                       "exa": FakeProvider("exa")}, FakeReader({"https://nih.gov/a": PAGE}))
    assert [e.url for e in out.evidence] == ["https://nih.gov/a"]
    assert out.evidence[0].providers == ("cited",)
    assert out.lead_status == (("https://nih.gov/a", "read"),)


async def test_unreadable_cited_page_is_recorded_not_used():
    out = await gather(_claim(["https://made-up.example/x"]), plan(_claim([])),
                       {"brave": FakeProvider("brave"), "exa": FakeProvider("exa")}, FakeReader({}))
    assert out.evidence == ()
    assert out.lead_status == (("https://made-up.example/x", "unreadable"),)


async def test_cited_page_without_the_statement_is_recorded():
    out = await gather(_claim(["https://a.org/x"]), plan(_claim([])),
                       {"brave": FakeProvider("brave"), "exa": FakeProvider("exa")},
                       FakeReader({"https://a.org/x": "Ibuprofen reduces fever in adults."}))
    assert out.evidence == ()
    assert out.lead_status == (("https://a.org/x", "no_matching_passage"),)


async def test_cited_forum_is_excluded():
    out = await gather(_claim(["https://www.reddit.com/r/x"]), plan(_claim([])),
                       {"brave": FakeProvider("brave"), "exa": FakeProvider("exa")},
                       FakeReader({"https://www.reddit.com/r/x": PAGE}))
    assert out.evidence == ()
    assert out.lead_status == (("https://www.reddit.com/r/x", "excluded"),)


async def test_lead_and_search_hit_merge_providers():
    brave = FakeProvider("brave", {"aspirin": ["https://nih.gov/a"]})
    out = await gather(_claim(["https://nih.gov/a"]), plan(_claim([])), {"brave": brave, "exa": FakeProvider("exa")},
                       FakeReader({"https://nih.gov/a": PAGE}))
    assert out.evidence[0].providers == ("brave", "cited")


def test_non_web_leads_ignored_and_contract_stays_optional():
    assert Claim(id="c", text="t", subject="s").leads == []
    GroundRequest(claims=[Claim(id="c", text="t", subject="s", leads=["https://a.org"])])
