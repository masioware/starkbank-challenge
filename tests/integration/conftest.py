import asyncio
import os
from contextlib import asynccontextmanager

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession as SQLModelAsyncSession

# Default to a dedicated test database to avoid touching production data.
TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://stark:stark@localhost:5432/starktest",
)
_ASYNCPG_DSN = TEST_DB_URL.replace("postgresql+asyncpg://", "postgresql://")
_ADMIN_DSN = _ASYNCPG_DSN.rsplit("/", 1)[0] + "/postgres"
_TEST_DB_NAME = TEST_DB_URL.rsplit("/", 1)[-1]


def _register_models() -> None:
    from app.models.invoice import InvoiceRecord  # noqa: F401
    from app.models.processed_event import ProcessedEvent  # noqa: F401
    from app.models.transfer import TransferRecord  # noqa: F401


async def _ensure_test_db() -> None:
    conn = await asyncpg.connect(_ADMIN_DSN)
    try:
        await conn.execute(f'CREATE DATABASE "{_TEST_DB_NAME}"')
    except asyncpg.exceptions.DuplicateDatabaseError:
        pass
    finally:
        await conn.close()


async def _create_schema(engine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
        await conn.run_sync(SQLModel.metadata.create_all)


async def _drop_schema(engine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()


# NullPool avoids binding connections to the setup event loop — each async
# operation opens a fresh connection in the currently running loop.
@pytest.fixture(scope="session")
def pg_engine():
    _register_models()
    engine = create_async_engine(TEST_DB_URL, echo=False, poolclass=NullPool)
    try:
        asyncio.run(_ensure_test_db())
        asyncio.run(_create_schema(engine))
    except Exception:
        yield None
        return
    yield engine
    asyncio.run(_drop_schema(engine))


@pytest.fixture
async def session_factory(pg_engine):
    if pg_engine is None:
        pytest.skip("PostgreSQL not available — run: docker compose up -d postgres")

    factory = async_sessionmaker(pg_engine, expire_on_commit=False, class_=SQLModelAsyncSession)

    async with pg_engine.begin() as conn:
        await conn.execute(
            text("TRUNCATE TABLE transfers, invoices, processed_events RESTART IDENTITY CASCADE")
        )

    @asynccontextmanager
    async def _make():
        async with factory() as session:
            yield session

    return _make


@pytest.fixture
async def db_session(session_factory):
    async with session_factory() as session:
        yield session
