from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def test_required_extensions_are_installed(session: AsyncSession) -> None:
    rows = await session.scalars(text("select extname from pg_extension"))
    assert {"vector", "unaccent"} <= set(rows)


async def test_polish_stemmer_reduces_inflected_forms(session: AsyncSession) -> None:
    row = await session.scalar(
        text("select to_tsvector('polish', 'remonty') @@ to_tsquery('polish', 'remont')")
    )
    assert row is True
