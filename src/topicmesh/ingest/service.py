import asyncio
import hashlib
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
import structlog
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from topicmesh.config import Settings
from topicmesh.ingest.chunk import ChunkDraft, Section, chunk_sections, count_tokens
from topicmesh.ingest.extract import ExtractedPage, PageLink, extract_page, is_noindex
from topicmesh.ingest.fetch import DisallowedError, Fetched, Fetcher, IngestError
from topicmesh.ingest.sitemap import discover_urls
from topicmesh.models import Chunk, Document, Link, Site

BOILERPLATE_MIN_PAGES = 3

log = structlog.get_logger()


@dataclass(frozen=True)
class IngestResult:
    documents_created: int
    documents_removed: int
    chunks_changed: int
    disallowed: int
    failed: int


@dataclass(frozen=True)
class _Page:
    url: str
    response: Fetched
    content: ExtractedPage | None


@dataclass(frozen=True)
class _Crawl:
    pages: list[_Page]
    disallowed: set[str]
    failed: set[str]


async def register_site(session: AsyncSession, url: str, role: str) -> Site:
    parts = urlsplit(url if "://" in url else f"https://{url}")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not a site URL: {url}")
    root_url = f"{parts.scheme}://{parts.netloc.lower()}/"
    site = await session.scalar(select(Site).where(Site.root_url == root_url))
    if site is None:
        site = Site(root_url=root_url, role=role)
        session.add(site)
        await session.flush()
    elif site.role != role:
        raise ValueError(f"{root_url} is already registered as {site.role}")
    return site


async def ingest_site(
    session: AsyncSession,
    site: Site,
    settings: Settings,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> IngestResult:
    """Bring the stored copy of a site in line with its sitemap. The caller commits."""
    fetcher = Fetcher(
        site.root_url,
        interval=settings.ingest_request_interval_seconds,
        concurrency=settings.ingest_concurrency,
        transport=transport,
    )
    async with fetcher:
        crawl = await _crawl(fetcher)
    return await _store(session, site, crawl, settings)


async def store_extracted(
    session: AsyncSession, site: Site, pages: Mapping[str, ExtractedPage], settings: Settings
) -> IngestResult:
    """Store pages extracted earlier, e.g. a frozen corpus, as if a crawl had just read them."""
    crawled = [
        _Page(url, Fetched(url=url, status=200, headers=httpx.Headers(), body=b""), content)
        for url, content in pages.items()
    ]
    return await _store(session, site, _Crawl(crawled, set(), set()), settings)


async def _crawl(fetcher: Fetcher) -> _Crawl:
    urls = await discover_urls(fetcher)
    disallowed: set[str] = set()
    failed: set[str] = set()

    async def load(url: str) -> _Page | None:
        try:
            response = await fetcher.get(url)
        except DisallowedError:
            disallowed.add(url)
            return None
        except IngestError as error:
            log.warning("page_failed", url=url, error=str(error))
            failed.add(url)
            return None
        readable = response.status == 200 and response.is_html
        content = extract_page(response.text, response.url) if readable else None
        return _Page(url, response, content)

    loaded = await asyncio.gather(*(load(url) for url in urls))
    if len(disallowed) == len(urls):
        raise DisallowedError(f"robots.txt disallows every page of {fetcher.root_url}")
    pages = [page for page in loaded if page is not None]
    return _Crawl(_drop_redirected_copies(pages), disallowed, failed)


def _drop_redirected_copies(pages: Sequence[_Page]) -> list[_Page]:
    """Keep content once when several sitemap URLs end at the same page."""
    owners = {page.url for page in pages if page.url == page.response.url}
    result = []
    for page in pages:
        if page.url != page.response.url:
            if page.response.url in owners:
                page = replace(page, content=None)
            owners.add(page.response.url)
        result.append(page)
    return result


async def _store(
    session: AsyncSession, site: Site, crawl: _Crawl, settings: Settings
) -> IngestResult:
    # Two concurrent runs for one site would otherwise insert the same documents twice.
    await session.execute(select(func.pg_advisory_xact_lock(site.id)))
    stored = {
        document.url: document
        for document in await session.scalars(select(Document).where(Document.site_id == site.id))
    }
    repeated = _repeated_texts(crawl.pages, await _stored_texts(session, site, crawl.failed))
    created = changed = 0
    for page in crawl.pages:
        sections = [
            replace(section, repeated=section.text in repeated)
            for section in (page.content.sections if page.content else [])
        ]
        drafts = chunk_sections(
            sections,
            count_tokens=count_tokens,
            max_tokens=settings.chunk_max_tokens,
            min_tokens=settings.chunk_min_tokens,
            overlap=settings.chunk_overlap_tokens,
        )
        document = stored.get(page.url)
        if document is None:
            document = Document(site_id=site.id, url=page.url)
            session.add(document)
            created += 1
        _update_document(document, page, sections)
        await session.flush()
        changed += await _sync_chunks(session, document, drafts)
        await _sync_links(session, document, page.content.links if page.content else [])

    gone = stored.keys() - {page.url for page in crawl.pages} - crawl.failed
    for url in gone:
        await session.delete(stored[url])
    await session.flush()
    await _flag_boilerplate(session, site)
    result = IngestResult(created, len(gone), changed, len(crawl.disallowed), len(crawl.failed))
    log.info("site_ingested", site_id=site.id, pages=len(crawl.pages), chunks_changed=changed)
    return result


async def _stored_texts(session: AsyncSession, site: Site, urls: set[str]) -> list[str]:
    query = (
        select(Document.id, Chunk.text)
        .join(Chunk, Chunk.document_id == Document.id)
        .where(Document.site_id == site.id, Document.url.in_(urls))
        .distinct()
    )
    return [text for _, text in await session.execute(query)]


def _repeated_texts(pages: Sequence[_Page], failed_page_texts: Sequence[str]) -> set[str]:
    """Find repeated blocks before chunking.

    A short call to action merged with its neighbour would get a different hash on every page,
    and the boilerplate pass could not see it. Pages that failed in this run count with their
    stored text; otherwise an outage would change the chunks of healthy pages.
    """
    counts = Counter(failed_page_texts)
    for page in pages:
        if page.content:
            counts.update({section.text for section in page.content.sections})
    return {text for text, count in counts.items() if count >= BOILERPLATE_MIN_PAGES}


def _update_document(document: Document, page: _Page, sections: Sequence[Section]) -> None:
    content, response = page.content, page.response
    document.final_url = response.url
    document.status = response.status
    document.title = content.title if content else None
    document.meta_description = content.meta_description if content else None
    document.canonical = content.canonical if content else None
    document.meta_robots = content.meta_robots if content else None
    document.indexable = (
        response.status == 200
        and not is_noindex(response.headers.get("x-robots-tag"))
        and not (content is not None and content.noindex)
    )
    document.content_hash = _hash(
        "\n\n".join("\n".join((*s.heading_path, s.text)) for s in sections)
    )
    document.fetched_at = datetime.now(UTC)


async def _sync_chunks(
    session: AsyncSession, document: Document, drafts: Sequence[ChunkDraft]
) -> int:
    """Keep unchanged rows, so that embeddings keyed by chunk id stay valid."""
    available: defaultdict[tuple[tuple[str, ...], str], list[Chunk]] = defaultdict(list)
    query = select(Chunk).where(Chunk.document_id == document.id).order_by(Chunk.ordinal)
    for chunk in await session.scalars(query):
        available[tuple(chunk.heading_path), chunk.content_hash].append(chunk)
    added = 0
    for ordinal, draft in enumerate(drafts):
        content_hash = _hash(draft.text)
        matches = available[draft.heading_path, content_hash]
        if matches:
            chunk = matches.pop(0)
            chunk.ordinal = ordinal
            chunk.token_count = draft.token_count
            continue
        added += 1
        session.add(
            Chunk(
                document_id=document.id,
                ordinal=ordinal,
                heading_path=list(draft.heading_path),
                text=draft.text,
                token_count=draft.token_count,
                content_hash=content_hash,
            )
        )
    stale = [chunk for matches in available.values() for chunk in matches]
    for chunk in stale:
        await session.delete(chunk)
    await session.flush()
    return added + len(stale)


async def _sync_links(session: AsyncSession, document: Document, links: list[PageLink]) -> None:
    await session.execute(delete(Link).where(Link.source_document_id == document.id))
    session.add_all(
        Link(
            source_document_id=document.id,
            target_url=link.target_url,
            anchor=link.anchor,
            paragraph=link.paragraph,
            in_body=link.in_body,
        )
        for link in links
    )


async def _flag_boilerplate(session: AsyncSession, site: Site) -> None:
    documents = select(Document.id).where(Document.site_id == site.id)
    repeated = (
        select(Chunk.content_hash)
        .where(Chunk.document_id.in_(documents))
        .group_by(Chunk.content_hash)
        .having(func.count(Chunk.document_id.distinct()) >= BOILERPLATE_MIN_PAGES)
    )
    flag = Chunk.content_hash.in_(repeated)
    await session.execute(
        update(Chunk)
        .where(Chunk.document_id.in_(documents), Chunk.is_boilerplate != flag)
        .values(is_boilerplate=flag)
        .execution_options(synchronize_session=False)
    )


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()
