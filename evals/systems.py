"""Systems under evaluation. Each returns page URLs, best first; pages may repeat."""

import re
from collections.abc import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from topicmesh.models import Chunk, Document, Site

Ranker = Callable[[str, str], Awaitable[list[str]]]
"""Rank the pages of a site (root URL) for a query."""


async def term_overlap(session: AsyncSession) -> Ranker:
    """Count distinct query words in each chunk: no stemming, no term weights."""
    rows = await session.execute(
        select(Site.root_url, Document.url, Chunk.heading_path, Chunk.text)
        .join(Document, Document.site_id == Site.id)
        .join(Chunk, Chunk.document_id == Document.id)
        .where(~Chunk.is_boilerplate)
    )
    chunks = [(root, url, _words(" ".join([*path, text]))) for root, url, path, text in rows]

    async def rank(site: str, query: str) -> list[str]:
        wanted = _words(query)
        scored = [(len(wanted & words), url) for root, url, words in chunks if root == site]
        return [url for score, url in sorted(scored, key=lambda s: (-s[0], s[1])) if score]

    return rank


SYSTEMS: dict[str, Callable[[AsyncSession], Awaitable[Ranker]]] = {"term-overlap": term_overlap}


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))
