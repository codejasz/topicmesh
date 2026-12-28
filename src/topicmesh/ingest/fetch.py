import asyncio
import re
from dataclasses import dataclass
from types import TracebackType
from typing import Self
from urllib.parse import urljoin

import httpx
from protego import Protego

from topicmesh.ingest.extract import same_site

USER_AGENT = "topicmesh"
MAX_BODY_BYTES = 10_000_000
MAX_REDIRECTS = 5


class IngestError(Exception):
    """The site, or one of its pages, could not be ingested."""


class DisallowedError(IngestError):
    pass


@dataclass(frozen=True)
class Fetched:
    url: str
    status: int
    headers: httpx.Headers
    body: bytes

    @property
    def is_html(self) -> bool:
        kind = self.headers.get("content-type", "text/html")
        return "html" in kind.lower()

    @property
    def text(self) -> str:
        declared = re.search(
            rb"charset=[\"']?([\w-]+)",
            self.headers.get("content-type", "").encode() + b" " + self.body[:2048],
            re.IGNORECASE,
        )
        try:
            return self.body.decode(declared[1].decode() if declared else "utf-8", "replace")
        except LookupError:
            return self.body.decode("utf-8", "replace")


class Fetcher:
    """Polite client for one site: robots.txt, rate limit, no requests to other hosts."""

    def __init__(
        self,
        root_url: str,
        *,
        interval: float,
        concurrency: int,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.root_url = root_url
        self._interval = interval
        self._robots: Protego | None = None
        self._slots = asyncio.Semaphore(concurrency)
        self._turn = asyncio.Lock()
        self._next_start = 0.0
        self._client = httpx.AsyncClient(
            transport=transport or httpx.AsyncHTTPTransport(retries=2),
            headers={"user-agent": USER_AGENT},
            timeout=20,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self._client.aclose()

    async def load_robots(self) -> list[str]:
        """Apply robots.txt to all later requests and return the sitemaps it lists."""
        response = await self.get(urljoin(self.root_url, "/robots.txt"))
        # A missing file allows everything; `get` raises when the server is failing.
        robots = Protego.parse(response.text if response.status == 200 else "")
        self._robots = robots
        self._interval = max(self._interval, robots.crawl_delay(USER_AGENT) or 0)
        return list(robots.sitemaps)

    async def get(self, url: str) -> Fetched:
        """Follow redirects within the site; a redirect that leaves it is returned as is."""
        for _ in range(MAX_REDIRECTS + 1):
            if self._robots is not None and not self._robots.can_fetch(url, USER_AGENT):
                raise DisallowedError(f"robots.txt disallows {url}")
            response = await self._request(url)
            location = response.headers.get("location")
            if not (300 <= response.status < 400 and location):
                return response
            url = urljoin(url, location)
            if not same_site(url, self.root_url):
                return Fetched(url, response.status, response.headers, b"")
        raise IngestError(f"too many redirects: {url}")

    async def _request(self, url: str) -> Fetched:
        async with self._slots:
            await self._wait_for_turn()
            try:
                async with self._client.stream("GET", url) as response:
                    if response.status_code >= 500 or response.status_code == 429:
                        raise IngestError(f"{url} returned {response.status_code}")
                    body = bytearray()
                    async for part in response.aiter_bytes():
                        body += part
                        if len(body) > MAX_BODY_BYTES:
                            raise IngestError(f"{url} is larger than {MAX_BODY_BYTES} bytes")
                    return Fetched(url, response.status_code, response.headers, bytes(body))
            except (httpx.HTTPError, httpx.InvalidURL) as error:
                raise IngestError(f"{url}: {type(error).__name__}") from error

    async def _wait_for_turn(self) -> None:
        async with self._turn:
            now = asyncio.get_running_loop().time()
            if self._next_start > now:
                await asyncio.sleep(self._next_start - now)
            self._next_start = max(now, self._next_start) + self._interval
