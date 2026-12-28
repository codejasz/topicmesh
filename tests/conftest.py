from collections.abc import AsyncIterator

import pytest
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from evals.database import prepare_test_database


@pytest.fixture(scope="session")
def database_url() -> URL:
    try:
        return prepare_test_database()
    except ValueError as error:
        pytest.exit(str(error), 1)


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
