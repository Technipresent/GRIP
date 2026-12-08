import pytest
from fastapi.testclient import TestClient

from grip.app import build_app, create_app
from tests.test_engine import make_engine

KEY = "k" * 40
BODY = {"claims": [{"id": "c1", "text": "Aspirin reduces fever in adults", "subject": "Aspirin"}]}


def test_health():
    assert TestClient(create_app(make_engine())).get("/health").json() == {"status": "ok", "contract_version": "2.0"}


def test_ground_endpoint():
    r = TestClient(create_app(make_engine())).post("/v1/ground", json=BODY)
    assert r.status_code == 200
    assert r.json()["results"][0]["verdict"] == "Supported"


def test_bad_request_rejected():
    r = TestClient(create_app(make_engine())).post("/v1/ground", json={"claims": []})
    assert r.status_code == 422


def test_ground_requires_key_when_configured():
    client = TestClient(create_app(make_engine(), api_key=KEY))
    assert client.post("/v1/ground", json=BODY).status_code == 401
    assert client.post("/v1/ground", json=BODY, headers={"X-GRIP-Key": "wrong"}).status_code == 401
    assert client.post("/v1/ground", json=BODY, headers={"X-GRIP-Key": KEY}).status_code == 200


def test_health_open_without_key():
    assert TestClient(create_app(make_engine(), api_key=KEY)).get("/health").status_code == 200


def test_build_app_refuses_without_strong_key(monkeypatch):
    monkeypatch.setenv("GRIP_API_KEY", "short")
    with pytest.raises(RuntimeError):
        build_app()


def test_ground_sends_heartbeats_then_valid_json(monkeypatch):
    """2026-12-08: Railway closes silent requests after 5 minutes; leading spaces keep it open, JSON still parses."""
    import asyncio
    import json as _json
    import grip.app as ga
    monkeypatch.setattr(ga, "HEARTBEAT_S", 0.01)
    eng = make_engine()
    real = eng.ground

    async def slow(req):
        await asyncio.sleep(0.05)
        return await real(req)
    eng.ground = slow
    r = TestClient(create_app(eng)).post("/v1/ground", json=BODY)
    assert r.status_code == 200 and r.text.startswith(" ")
    assert _json.loads(r.text)["contract_version"] == "2.0"


def test_submit_then_poll():
    """2026-12-08: claims are submitted as a job and the result is polled, so no request stays open for long."""
    import time as _t
    client = TestClient(create_app(make_engine()))
    r = client.post("/v1/ground/jobs", json=BODY)
    assert r.status_code == 202
    jid = r.json()["job_id"]
    for _ in range(50):
        p = client.get(f"/v1/ground/jobs/{jid}").json()
        if p["status"] != "running":
            break
        _t.sleep(0.02)
    assert p["status"] == "done" and p["result"]["contract_version"] == "2.0"
    assert client.get("/v1/ground/jobs/nope").status_code == 404


def test_jobs_need_the_key():
    client = TestClient(create_app(make_engine(), api_key=KEY))
    assert client.post("/v1/ground/jobs", json=BODY).status_code == 401
    assert client.get("/v1/ground/jobs/x").status_code == 401
