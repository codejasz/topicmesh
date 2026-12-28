from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from topicmesh.config import Settings, get_settings
from topicmesh.db import get_session_factory
from topicmesh.ingest import service
from topicmesh.ingest.fetch import IngestError
from topicmesh.ingest.service import IngestResult
from topicmesh.models import Site

router = APIRouter(prefix="/sites", tags=["sites"])


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        yield session


@router.post("/{site_id}/ingest")
async def ingest(
    site_id: int,
    session: Annotated[AsyncSession, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IngestResult:
    site = await session.get(Site, site_id)
    if site is None:
        raise HTTPException(404, "site not found")
    try:
        result = await service.ingest_site(session, site, settings)
    except IngestError as error:
        raise HTTPException(502, str(error)) from error
    await session.commit()
    return result
