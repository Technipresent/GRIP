"""GRIP HTTP service. Run: uvicorn grip.app:build_app --factory --host 0.0.0.0 --port $PORT"""
import asyncio
import hmac
import os

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse

from grip.checkers.http_checker import HttpChecker
from grip.contracts import CONTRACT_VERSION, GroundRequest, GroundResponse
from grip.engine import Engine
from grip.meaning import Thresholds
from grip.providers.brave import BraveProvider
from grip.providers.exa import ExaProvider
from grip.reader import DirectReader


HEARTBEAT_S = 20.0


def create_app(engine: Engine, api_key: str | None = None) -> FastAPI:
    app = FastAPI(title="GRIP Grounding Engine", version="2.0.0")

    def authorise(supplied: str | None) -> None:
        if api_key and not (supplied and hmac.compare_digest(supplied, api_key)):
            raise HTTPException(status_code=401, detail="missing or wrong X-GRIP-Key")

    @app.get("/health")
    async def health():
        return {"status": "ok", "contract_version": CONTRACT_VERSION}

    @app.post("/v1/ground", response_model=GroundResponse)
    async def ground(request: GroundRequest, x_grip_key: str | None = Header(default=None)):
        authorise(x_grip_key)
        # 2026-12-08 (TechniRx run 10): Railway closes an HTTP request after 5 minutes with no bytes sent.
        # Thorough grounding can take longer, so a space (valid leading JSON whitespace) is sent every
        # HEARTBEAT_S seconds until the result is ready. Railway's ceiling is then 15 minutes.
        async def body():
            task = asyncio.ensure_future(engine.ground(request))
            while True:
                done, _ = await asyncio.wait({task}, timeout=HEARTBEAT_S)
                if done:
                    break
                yield b" "
            try:
                yield task.result().model_dump_json().encode("utf-8")
            except Exception as exc:  # noqa: BLE001 -- the caller sees a contract mismatch, never a partial result
                yield ('{"error": "%s"}' % type(exc).__name__).encode("utf-8")
        return StreamingResponse(body(), media_type="application/json")

    return app


def build_engine_from_env() -> Engine:
    # 2026-12-08 (TechniRx run 10): one shared connection pool (100 connections) served searches, page reads and
    # checkers. Exhaustive reading queued hundreds of page fetches, searches timed out waiting for a connection
    # ("provider-outage") and pages failed ("no-usable-evidence"). Each role now has its own pool, and a request
    # waits for a free connection instead of failing.
    def pool(n):
        return httpx.AsyncClient(limits=httpx.Limits(max_connections=n, max_keepalive_connections=n),
                                 timeout=httpx.Timeout(30.0, pool=None))
    providers = {"brave": BraveProvider(os.environ.get("BRAVE_API_KEY", ""), pool(40)),
                 "exa": ExaProvider(os.environ.get("EXA_API_KEY", ""), pool(20))}
    checkers = [HttpChecker("hhem", os.environ["HHEM_URL"], pool(8)),
                HttpChecker("minicheck", os.environ["MINICHECK_URL"], pool(8))]
    client = pool(int(os.environ.get("GRIP_READ_CONNECTIONS") or 64))
    thresholds = Thresholds(float(os.environ.get("SUPPORT_THRESHOLD", "0.8")),
                            float(os.environ.get("CONTRADICT_THRESHOLD", "0.2")))
    return Engine(providers, DirectReader(client), checkers, thresholds)


def build_app() -> FastAPI:
    api_key = os.environ.get("GRIP_API_KEY", "")
    if len(api_key) < 32:
        raise RuntimeError("GRIP_API_KEY missing or shorter than 32 characters; refusing to serve")
    return create_app(build_engine_from_env(), api_key=api_key)
