"""Page reading: fetch a page and reduce it to plain sentences."""
import asyncio
import re
from html.parser import HTMLParser

import httpx


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "svg"}
    BLOCK = {"p", "div", "li", "ul", "ol", "br", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "tr",
             "section", "article", "blockquote", "figcaption", "dd", "dt", "title", "table"}

    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    p = _Text()
    p.feed(html)
    lines = (re.sub(r"[^\S\n]+", " ", line).strip() for line in "".join(p.parts).split("\n"))
    return "\n".join(line for line in lines if line)


_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for block in text.split("\n") for s in _SPLIT.split(block) if s.strip()]


READ_IN_FLIGHT = 48     # pages fetched at once; the rest wait their turn (never fail for waiting)
READ_RETRIES = 1


class DirectReader:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._gate = asyncio.Semaphore(READ_IN_FLIGHT)

    async def _get(self, url: str):
        last = None
        for _ in range(READ_RETRIES + 1):
            try:
                async with self._gate:
                    r = await self.client.get(url, timeout=httpx.Timeout(30.0, pool=None), follow_redirects=True,
                                              headers={"User-Agent": "GRIP-Grounding/2.0"})
                if r.status_code in (429, 502, 503, 504):
                    last = httpx.HTTPStatusError(str(r.status_code), request=r.request, response=r)
                    continue
                return r
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last = exc
        raise last

    async def read(self, url: str) -> str:
        r = await self._get(url)
        r.raise_for_status()
        if "pdf" in (r.headers.get("content-type") or "").lower() or r.content[:5] == b"%PDF-":
            return pdf_to_text(r.content)
        text = r.text if r.charset_encoding else r.content.decode("utf-8", errors="replace")
        return html_to_text(text)


def pdf_to_text(data: bytes) -> str:
    """2026-12-08: guidelines and drug labels are often PDFs; read as HTML they gave no sentences."""
    import io

    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)
