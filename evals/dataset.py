import hashlib
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from topicmesh.config import Settings
from topicmesh.ingest.chunk import Section
from topicmesh.ingest.extract import ExtractedPage
from topicmesh.ingest.service import register_site, store_extracted

Stratum = Literal["gsc", "inflection", "paraphrase", "benchmark"]
# The form register_site stores. Another spelling would match no page and score 0 silently.
SiteRoot = Annotated[str, Field(pattern=r"^https?://[^/\sA-Z]+/$")]


class Row(BaseModel):
    # Forbidding extra fields also keeps click and impression columns out of the repository.
    model_config = ConfigDict(extra="forbid", frozen=True)


class CorpusSection(Row):
    heading_path: tuple[str, ...]
    text: str


class CorpusPage(Row):
    url: str
    site: SiteRoot
    title: str | None
    fetched_at: date
    sections: tuple[CorpusSection, ...]


class Grade(Row):
    grade: int = Field(ge=0, le=3)
    graded_by: Literal["human", "umbrela", "synthetic", "benchmark"]


class GoldenQuery(Row):
    id: str
    query: str
    stratum: Stratum
    site: SiteRoot
    grades: dict[str, Grade]
    provenance: str
    graded_at: date


@dataclass(frozen=True)
class Dataset:
    name: str
    pages: Sequence[CorpusPage]
    queries: Sequence[GoldenQuery]
    fingerprint: str

    def __post_init__(self) -> None:
        known = {(page.site, page_path(page.url)) for page in self.pages}
        if len(known) != len(self.pages):
            raise ValueError("the corpus lists a page twice")
        repeated = [id_ for id_, n in Counter(q.id for q in self.queries).items() if n > 1]
        if repeated:
            raise ValueError(f"repeated query ids: {repeated}")
        for query in self.queries:
            if missing := {path for path in query.grades if (query.site, path) not in known}:
                raise ValueError(f"{query.id} grades pages outside the corpus: {sorted(missing)}")

    @classmethod
    def load(cls, directory: Path) -> Self:
        corpus = (directory / "corpus.jsonl").read_bytes()
        queries = (directory / "queries.jsonl").read_bytes()
        return cls(
            name=directory.name,
            pages=[CorpusPage.model_validate_json(line) for line in corpus.splitlines()],
            queries=[GoldenQuery.model_validate_json(line) for line in queries.splitlines()],
            fingerprint=hashlib.sha256(corpus + b"\0" + queries).hexdigest(),
        )


def page_path(url: str) -> str:
    return urlsplit(url).path or "/"


async def load_corpus(
    session: AsyncSession, pages: Sequence[CorpusPage], settings: Settings
) -> None:
    """Store the corpus through the ingest path, so chunking changes reach the evals."""
    for root_url in sorted({page.site for page in pages}):
        site = await register_site(session, root_url, "own")
        content = {page.url: _extracted(page) for page in pages if page.site == root_url}
        await store_extracted(session, site, content, settings)


def _extracted(page: CorpusPage) -> ExtractedPage:
    return ExtractedPage(
        title=page.title,
        meta_description=None,
        canonical=None,
        meta_robots=None,
        sections=[Section(section.heading_path, section.text) for section in page.sections],
        links=[],
    )
