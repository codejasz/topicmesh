from httpx import ASGITransport, AsyncClient

from topicmesh.api.app import create_app


async def test_health_returns_ok() -> None:
    async with AsyncClient(transport=ASGITransport(create_app()), base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
