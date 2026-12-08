"""Brave search adapter (keyword index)."""
import asyncio
import os

import httpx

from grip.providers.base import ProviderError, SearchHit

URL = "https://api.search.brave.com/res/v1/web/search"


# 2026-12-08: every ratified host is now searched, so a job sends many more queries. Requests in flight are capped
# and a rate-limit answer (429) is retried after the wait Brave asks for, instead of failing the claim.
# Founder 2026-12-08: reliability first; waiting is acceptable. 20 in flight stays under the Search plan's
# 50 requests per second; BRAVE_MAX_IN_FLIGHT on Railway changes it without a code change.
MAX_IN_FLIGHT = int(os.environ.get("BRAVE_MAX_IN_FLIGHT") or 20)
RETRIES_429 = 10


class BraveProvider:
    name = "brave"

    def __init__(self, api_key: str, client: httpx.AsyncClient, sleep=asyncio.sleep):
        self.api_key = api_key
        self.client = client
        self._gate = asyncio.Semaphore(MAX_IN_FLIGHT)
        self._sleep = sleep

    async def search(self, query: str, limit: int = 20) -> list[SearchHit]:   # Brave maximum (2026-12-08)
        if not self.api_key:
            raise ProviderError("brave: no key configured")
        try:
            for attempt in range(RETRIES_429 + 1):
                async with self._gate:
                    r = await self.client.get(URL, params={"q": query, "count": limit},
                                              headers={"X-Subscription-Token": self.api_key,
                                                       "Accept": "application/json"}, timeout=httpx.Timeout(30.0, pool=None))
                if r.status_code != 429 or attempt == RETRIES_429:
                    break
                try:
                    wait = float(r.headers.get("Retry-After") or 0)
                except ValueError:
                    wait = 0.0
                await self._sleep(max(wait, 1.0 * (attempt + 1)))
            r.raise_for_status()
            results = r.json().get("web", {}).get("results", [])
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(f"brave: {exc}") from exc
        return [SearchHit(url=x["url"], title=x.get("title", ""), snippet=x.get("description", ""),
                          provider=self.name) for x in results[:limit] if x.get("url")]
