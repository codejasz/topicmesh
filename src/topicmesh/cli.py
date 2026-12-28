import asyncio
from dataclasses import asdict
from enum import StrEnum
from typing import Annotated

import typer

from topicmesh.config import get_settings
from topicmesh.db import get_session_factory
from topicmesh.ingest import service
from topicmesh.ingest.fetch import IngestError
from topicmesh.ingest.service import IngestResult

app = typer.Typer(no_args_is_help=True)


class SiteRole(StrEnum):
    own = "own"
    competitor = "competitor"


@app.callback()
def main() -> None:
    """Semantic index of a site, its competitors and its search queries."""


@app.command()
def ingest(
    site: Annotated[str, typer.Argument(help="Root URL of the site")],
    role: Annotated[SiteRole, typer.Option(help="Whose site this is")],
) -> None:
    """Fetch the pages listed in the site's sitemap and store their chunks and links."""
    try:
        result = asyncio.run(_ingest(site, role))
    except (IngestError, ValueError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error
    for name, value in asdict(result).items():
        typer.echo(f"{name}: {value}")


async def _ingest(url: str, role: SiteRole) -> IngestResult:
    async with get_session_factory()() as session, session.begin():
        site = await service.register_site(session, url, role)
        return await service.ingest_site(session, site, get_settings())
