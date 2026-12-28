import gzip
import io
import zlib
from urllib.parse import urldefrag, urljoin
from xml.etree import ElementTree

from topicmesh.ingest.extract import same_site
from topicmesh.ingest.fetch import MAX_BODY_BYTES, Fetcher, IngestError

MAX_SITEMAPS = 100


class _NoDoctypeBuilder(ElementTree.TreeBuilder):
    """Sitemaps need no DTD, and entity declarations in one can expand without a useful bound."""

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise IngestError("the sitemap declares a DTD")


async def discover_urls(fetcher: Fetcher) -> list[str]:
    """Return the page URLs of the site, in sitemap order and without duplicates."""
    listed = await fetcher.load_robots()
    queue = listed or [urljoin(fetcher.root_url, "/sitemap.xml")]
    seen: set[str] = set()
    pages: dict[str, None] = {}
    while queue:
        url = queue.pop(0)
        if url in seen or not same_site(url, fetcher.root_url):
            continue
        seen.add(url)
        if len(seen) > MAX_SITEMAPS:
            raise IngestError(f"more than {MAX_SITEMAPS} sitemaps")
        response = await fetcher.get(url)
        if response.status != 200:
            raise IngestError(f"sitemap {url} returned {response.status}")
        kind, locations = _parse(response.body, url)
        if kind == "sitemapindex":
            queue.extend(locations)
        else:
            on_site = (loc for loc in locations if same_site(loc, fetcher.root_url))
            pages.update(dict.fromkeys(urldefrag(loc).url for loc in on_site))
    if not pages:
        raise IngestError("the sitemap lists no pages of this site")
    return list(pages)


def _parse(body: bytes, url: str) -> tuple[str, list[str]]:
    try:
        if body.startswith(b"\x1f\x8b"):
            body = gzip.GzipFile(fileobj=io.BytesIO(body)).read(MAX_BODY_BYTES)
        root = ElementTree.fromstring(
            body, parser=ElementTree.XMLParser(target=_NoDoctypeBuilder())
        )
    except (ElementTree.ParseError, OSError, EOFError, zlib.error) as error:
        raise IngestError(f"sitemap {url} is not valid XML") from error
    # Direct children only: image and video extensions nest their own <loc>.
    locations = [(loc.text or "").strip() for loc in root.findall("{*}*/{*}loc")]
    return root.tag.rpartition("}")[2], [loc for loc in locations if loc]
