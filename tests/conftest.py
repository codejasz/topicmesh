import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url, text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "postgresql+asyncpg://topicmesh:topicmesh@127.0.0.1:5433/topicmesh_test"


async def _create_database_if_missing(url: URL) -> None:
    engine = create_async_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    async with engine.connect() as connection:
        exists = await connection.scalar(
            text("select 1 from pg_database where datname = :name"), {"name": url.database}
        )
        if not exists:
            name = engine.dialect.identifier_preparer.quote(url.database or "")
            await connection.execute(text(f"create database {name}"))
    await engine.dispose()


@pytest.fixture(scope="session")
def database_url() -> URL:
    url = make_url(os.environ.get("TEST_DATABASE_URL", DEFAULT_URL))
    if not (url.database or "").endswith("_test"):
        pytest.exit(f"refusing to run: database {url.database!r} does not end in '_test'", 1)
    asyncio.run(_create_database_if_missing(url))
    config = Config(ROOT / "alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    return url


@pytest.fixture
async def session(database_url: URL) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        async with AsyncSession(
            connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as db_session:
            yield db_session
        await transaction.rollback()
    await engine.dispose()
