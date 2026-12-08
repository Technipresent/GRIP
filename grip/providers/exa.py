"""Exa search adapter (meaning index)."""
import asyncio

import httpx

from grip.providers.base import ProviderError, SearchHit

URL = "https://api.exa.ai/search"
RETRIES_429 = 10


class ExaProvider:
    name = "exa"

    def __init__(self, api_key: str, client: httpx.AsyncClient, sleep=asyncio.sleep):
        self.api_key = api_key
        self.client = client
        self._sleep = sleep

    async def search(self, query: str, limit: int = 25, domains: tuple[str, ...] = ()) -> list[SearchHit]:   # was 10 (2026-12-08)
        if not self.api_key:
            raise ProviderError("exa: no key configured")
        body = {"query": query, "numResults": limit}
        if domains:
            body["includeDomains"] = list(domains)     # Exa restricts by parameter, not by site: text
        try:
            for attempt in range(RETRIES_429 + 1):   # 2026-12-08: a rate-limit answer is waited out, as for Brave
                r = await self.client.post(URL, json=body, headers={"x-api-key": self.api_key},
                                           timeout=httpx.Timeout(30.0, pool=None))
                if r.status_code != 429 or attempt == RETRIES_429:
                    break
                try:
                    wait = float(r.headers.get("Retry-After") or 0)
                except ValueError:
                    wait = 0.0
                await self._sleep(max(wait, 1.0 * (attempt + 1)))
            r.raise_for_status()
            results = r.json().get("results", [])
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"exa: {exc}") from exc
        return [SearchHit(url=x["url"], title=x.get("title") or "", snippet=x.get("text") or "",
                          provider=self.name) for x in results[:limit] if x.get("url")]
