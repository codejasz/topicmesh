from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from topicmesh.api.app import create_app
from topicmesh.api.sites import get_session
from topicmesh.ingest import service
from topicmesh.ingest.fetch import IngestError
from topicmesh.ingest.service import IngestResult


@pytest.fixture
async def client(session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as client:
        yield client


async def test_unknown_site_returns_404(client: AsyncClient) -> None:
    assert (await client.post("/sites/0/ingest")).status_code == 404


async def test_ingest_result_and_failure_are_reported(
    client: AsyncClient, session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    site = await service.register_site(session, "https://fixture.test/", "own")

    async def succeed(*args: object) -> IngestResult:
        return IngestResult(1, 0, 2, 0, 0)

    async def fail(*args: object) -> IngestResult:
        raise IngestError("sitemap returned 500")

    monkeypatch.setattr(service, "ingest_site", succeed)
    response = await client.post(f"/sites/{site.id}/ingest")
    assert (response.status_code, response.json()["chunks_changed"]) == (200, 2)

    monkeypatch.setattr(service, "ingest_site", fail)
    response = await client.post(f"/sites/{site.id}/ingest")
    assert (response.status_code, response.json()["detail"]) == (502, "sitemap returned 500")
