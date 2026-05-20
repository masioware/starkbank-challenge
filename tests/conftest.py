from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient


def make_stark_event(
    *,
    event_id: str = "evt-1",
    subscription: str = "invoice",
    log_type: str = "credited",
    invoice_id: str = "inv-1",
    amount: int = 10_000,
    fee: int = 200,
) -> MagicMock:
    invoice = MagicMock(id=invoice_id, amount=amount, fee=fee)
    log = MagicMock(type=log_type, invoice=invoice)
    return MagicMock(id=event_id, subscription=subscription, log=log)


@pytest.fixture
def stark_event():
    return make_stark_event()


@pytest.fixture
def mock_session():
    session = AsyncMock()
    session.add = MagicMock()  # add() is synchronous in SQLAlchemy async sessions
    return session


@pytest.fixture
def mock_async_session_factory(mock_session):
    """Patches async_session context manager to yield a shared AsyncMock session."""
    @asynccontextmanager
    async def _factory():
        yield mock_session

    return _factory


async def fake_to_thread(fn, *args, **kwargs):
    """Replaces asyncio.to_thread with a direct synchronous call (for unit tests)."""
    return fn(*args, **kwargs)


@pytest.fixture
def webhook_test_app():
    from app.adapters.database import get_session
    from app.controllers import webhook

    app = FastAPI()
    app.include_router(webhook.router)

    async def override_get_session():
        yield AsyncMock()

    app.dependency_overrides[get_session] = override_get_session
    return app


@pytest.fixture
async def webhook_client(webhook_test_app):
    async with AsyncClient(
        transport=ASGITransport(app=webhook_test_app), base_url="http://test"
    ) as client:
        yield client


@pytest.fixture
def health_test_app():
    from app.controllers import health

    app = FastAPI()
    app.include_router(health.router)
    app.state.cycles_completed = 3
    app.state.scheduler_running = True
    return app


@pytest.fixture
async def health_client(health_test_app):
    async with AsyncClient(
        transport=ASGITransport(app=health_test_app), base_url="http://test"
    ) as client:
        yield client
