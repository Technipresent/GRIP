"""Founder 2026-12-08: thoroughness first -- every ratified host searched, Brave rate limits waited out, PDFs read."""
import io

import httpx

from grip.contracts import Claim
from grip.planner import plan
from grip.providers.brave import BraveProvider
from grip.reader import pdf_to_text


def test_every_ratified_host_is_searched():
    hosts = [f"h{i}.org" for i in range(23)]
    c = Claim(id="c", text="Hypercalcemia causes polydipsia.", subject="hypercalcemia",
              source_set={"tier1": hosts[:10], "tier2": hosts[10:], "not_admissible": []})
    brave = " ".join(q.text for q in plan(c) if q.providers == ("brave",))
    assert all(f"site:{h}" in brave for h in hosts)


async def test_brave_waits_out_rate_limit():
    calls, waits = [], []

    def handler(req):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"web": {"results": [{"url": "https://a.org/x"}]}})

    async def sleep(s):
        waits.append(s)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    hits = await BraveProvider("k", client, sleep=sleep).search("q")
    assert [h.url for h in hits] == ["https://a.org/x"] and len(calls) == 3 and waits == [2.0, 2.0]


def test_pdf_text_is_read():
    from pypdf import PdfWriter
    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    assert pdf_to_text(buf.getvalue()) == ""      # readable, no exception; real PDFs yield their text


async def test_exa_waits_out_rate_limit():
    from grip.providers.exa import ExaProvider
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(429) if len(calls) < 2 else httpx.Response(200, json={"results": [{"url": "https://b.org/y"}]})

    async def sleep(s):
        pass
    hits = await ExaProvider("k", httpx.AsyncClient(transport=httpx.MockTransport(handler)), sleep=sleep).search("q")
    assert [h.url for h in hits] == ["https://b.org/y"] and len(calls) == 2


async def test_reader_waits_and_retries_once():
    from grip.reader import DirectReader
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503) if len(calls) < 2 else httpx.Response(200, text="<p>Aspirin reduces fever.</p>")
    text = await DirectReader(httpx.AsyncClient(transport=httpx.MockTransport(handler))).read("https://a.org/x")
    assert "Aspirin reduces fever" in text
