"""GRIP-STATUS-SPEC v2.2: H1 to H4."""
import asyncio

from fastapi.testclient import TestClient

from grip.app import create_app
from grip.contracts import Claim
from tests.test_engine import make_engine

KEY = "k" * 40


def test_H1_status_needs_the_key_and_reports_build_providers_checkers_and_queue(monkeypatch):
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "abcdef1234567890")
    c = TestClient(create_app(make_engine(), api_key=KEY))
    assert c.get("/v1/status").status_code == 401
    r = c.get("/v1/status", headers={"X-GRIP-Key": KEY})
    assert r.status_code == 200
    b = r.json()
    assert b["status"] == "ok" and b["contract_version"] == "2.0" and b["build"] == "abcdef123456"
    assert {"started_at", "providers", "checkers", "queue"} <= set(b)
    assert all(isinstance(v, bool) for v in b["providers"].values())


def test_H2_queue_counts_completed_failed_and_in_flight_claims():
    eng = make_engine()
    asyncio.run(eng.ground_claim(Claim(id="c", text="Aspirin reduces fever in adults", subject="Aspirin")))
    q = eng.stats()
    assert q["completed"] == 1 and q["failed"] == 0 and q["in_flight"] == 0 and q["longest_in_flight_s"] == 0.0


def test_H2b_a_claim_that_raises_is_counted_failed_and_not_left_in_flight():
    eng = make_engine()

    async def boom(*a, **k):
        raise RuntimeError("x")
    eng.reader.read = boom
    eng.providers = {"brave": None}
    try:
        asyncio.run(eng.ground_claim(Claim(id="c", text="Aspirin reduces fever", subject="Aspirin")))
    except Exception:
        pass
    q = eng.stats()
    assert q["failed"] == 1 and q["in_flight"] == 0


def test_H3_the_report_holds_no_secret_or_claim_text():
    c = TestClient(create_app(make_engine(), api_key=KEY))
    text = c.get("/v1/status", headers={"X-GRIP-Key": KEY}).text
    assert KEY not in text and "Aspirin" not in text
