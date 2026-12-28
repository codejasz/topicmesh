import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from topicmesh.config import Settings
from topicmesh.ingest import service
from topicmesh.ingest.fetch import IngestError
from topicmesh.ingest.service import IngestResult
from topicmesh.models import Chunk, Document, Link

from .conftest import FixtureSite

SETTINGS = Settings(ingest_request_interval_seconds=0)


async def ingest_site(session: AsyncSession, site: FixtureSite) -> IngestResult:
    row = await service.register_site(session, site.root_url, "own")
    return await service.ingest_site(session, row, SETTINGS, transport=site.transport())


async def boilerplate_texts(session: AsyncSession) -> set[str]:
    return set(await session.scalars(select(Chunk.text).where(Chunk.is_boilerplate)))


async def document(session: AsyncSession, path: str) -> Document:
    url = f"https://fixture.test{path}"
    return (
        await session.execute(
            select(Document).where(Document.url == url).execution_options(populate_existing=True)
        )
    ).scalar_one()


async def chunks(session: AsyncSession, path: str) -> list[Chunk]:
    doc = await document(session, path)
    query = select(Chunk).where(Chunk.document_id == doc.id).order_by(Chunk.ordinal)
    return list(await session.scalars(query))


async def test_first_ingest_stores_every_allowed_sitemap_url(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    result = await ingest_site(session, fixture_site)
    assert (result.documents_created, result.disallowed, result.failed) == (5, 1, 0)
    assert result.chunks_changed == await session.scalar(select(func.count()).select_from(Chunk))


async def test_second_ingest_changes_nothing(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    ids = set(await session.scalars(select(Chunk.id)))
    second = await ingest_site(session, fixture_site)
    assert (second.documents_created, second.chunks_changed) == (0, 0)
    assert set(await session.scalars(select(Chunk.id))) == ids


async def test_disallowed_url_is_never_requested(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    fixture_site.respond("/promocja/", 302, location="/private/promocja/")
    await ingest_site(session, fixture_site)
    assert not [p for p in fixture_site.requested_paths if p.startswith("/private/")]


async def test_chunk_repeated_on_three_pages_is_boilerplate(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    assert await boilerplate_texts(session) == {fixture_site.cta_text}


async def test_navigation_and_footer_never_become_chunks(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    text = "\n".join(await session.scalars(select(Chunk.text)))
    assert "Stopka" not in text and "Start" not in text and "indeksuj" not in text


async def test_canonical_and_meta_robots_are_stored(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    fixture_site.routes["/"] = lambda: httpx.Response(
        200, text="<main>x</main>", headers={"content-type": "text/html", "x-robots-tag": "noindex"}
    )
    await ingest_site(session, fixture_site)
    offer = await document(session, "/oferta/")
    promo = await document(session, "/promocja/")
    assert (offer.canonical, offer.meta_robots) == ("https://fixture.test/oferta/", None)
    assert offer.indexable is True
    assert (promo.canonical, promo.meta_robots) == (
        "https://fixture.test/oferta/",
        "NOINDEX, follow",
    )
    assert promo.indexable is False
    assert (await document(session, "/")).indexable is False


async def test_redirect_and_404_have_documents_but_no_chunks(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    moved, missing = await document(session, "/stara-oferta/"), await document(session, "/brak/")
    assert (moved.final_url, moved.status) == ("https://fixture.test/oferta/", 200)
    assert (missing.status, missing.indexable) == (404, False)
    assert await chunks(session, "/stara-oferta/") == await chunks(session, "/brak/") == []


async def test_removed_section_removes_only_its_chunk(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    before = {c.id: c.heading_path for c in await chunks(session, "/oferta/")}
    fixture_site.replace("/oferta/", "<p>Zakres prac ustalamy przed rozpoczęciem remontu.</p>", "")
    result = await ingest_site(session, fixture_site)
    after = await chunks(session, "/oferta/")
    assert result.chunks_changed == 1
    assert {c.id for c in after} == {i for i, path in before.items() if path != ["Oferta"]}
    assert [c.ordinal for c in after] == list(range(len(after)))


async def test_server_error_keeps_the_previous_content(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    fixture_site.respond("/promocja/", 503)
    result = await ingest_site(session, fixture_site)
    assert (result.failed, result.documents_removed, result.chunks_changed) == (1, 0, 0)
    assert await chunks(session, "/promocja/")
    assert await boilerplate_texts(session) == {fixture_site.cta_text}


async def test_url_dropped_from_the_sitemap_is_removed(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    fixture_site.replace("/sitemap-0.xml", "<url><loc>https://fixture.test/brak/</loc></url>", "")
    assert (await ingest_site(session, fixture_site)).documents_removed == 1


async def test_links_are_stored_once_per_ingest(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    await ingest_site(session, fixture_site)
    await ingest_site(session, fixture_site)
    doc = await document(session, "/")
    links = list(await session.scalars(select(Link).where(Link.source_document_id == doc.id)))
    body = [link for link in links if link.target_url.endswith("/oferta/") and link.in_body]
    assert [link.anchor for link in body] == ["pełną ofertę remontów"]
    assert body[0].paragraph is not None and body[0].paragraph.startswith("Wykonujemy remonty")


@pytest.mark.parametrize(
    ("path", "status"), [("/robots.txt", 503), ("/sitemap-0.xml", 500), ("/sitemap-index.xml", 404)]
)
async def test_failed_discovery_leaves_the_index_untouched(
    session: AsyncSession, fixture_site: FixtureSite, path: str, status: int
) -> None:
    await ingest_site(session, fixture_site)
    before = await session.scalar(select(func.count()).select_from(Chunk))
    fixture_site.respond(path, status)
    with pytest.raises(IngestError):
        await ingest_site(session, fixture_site)
    assert await session.scalar(select(func.count()).select_from(Chunk)) == before


async def test_site_that_disallows_everything_is_skipped(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    fixture_site.replace("/robots.txt", "Disallow: /private/", "Disallow: /")
    with pytest.raises(IngestError, match=r"robots\.txt"):
        await ingest_site(session, fixture_site)
    assert set(fixture_site.requested_paths) == {"/robots.txt"}


async def test_default_sitemap_is_used_when_robots_is_missing(
    session: AsyncSession, fixture_site: FixtureSite
) -> None:
    fixture_site.routes["/sitemap.xml"] = fixture_site.routes["/sitemap-0.xml"]
    del fixture_site.routes["/robots.txt"]
    assert (await ingest_site(session, fixture_site)).disallowed == 0


async def test_site_role_cannot_change_silently(session: AsyncSession) -> None:
    await service.register_site(session, "https://FIXTURE.test", "own")
    with pytest.raises(ValueError, match="registered as own"):
        await service.register_site(session, "https://fixture.test/", "competitor")
