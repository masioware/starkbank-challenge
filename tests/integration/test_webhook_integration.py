from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from app.adapters.database import get_session
from app.controllers import webhook
from app.models.processed_event import ProcessedEvent
from tests.conftest import fake_to_thread


def _fake_event(event_id: str, log_type: str = "credited") -> MagicMock:
    invoice = MagicMock()
    invoice.id = "inv-1"
    invoice.amount = 10_000
    invoice.fee = 200
    log = MagicMock()
    log.type = log_type
    log.invoice = invoice
    event = MagicMock()
    event.id = event_id
    event.subscription = "invoice"
    event.log = log
    return event


@pytest.fixture
def webhook_app(session_factory):
    app = FastAPI()
    app.include_router(webhook.router)

    async def _override():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = _override
    return app


async def test_credited_event_creates_processed_event_in_db(webhook_app, db_session):
    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=_fake_event("evt-w1")), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()
        async with AsyncClient(transport=ASGITransport(app=webhook_app), base_url="http://test") as client:
            response = await client.post("/webhook", content=b"{}", headers={"Digital-Signature": "sig"})

    assert response.status_code == 200
    result = await db_session.exec(select(ProcessedEvent).where(ProcessedEvent.event_id == "evt-w1"))
    assert result.first() is not None


async def test_duplicate_webhook_is_idempotent(webhook_app, db_session):
    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=_fake_event("evt-dup")), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()
        async with AsyncClient(transport=ASGITransport(app=webhook_app), base_url="http://test") as client:
            r1 = await client.post("/webhook", content=b"{}", headers={"Digital-Signature": "sig"})
            r2 = await client.post("/webhook", content=b"{}", headers={"Digital-Signature": "sig"})

    assert r1.status_code == 200
    assert r2.status_code == 200

    result = await db_session.exec(select(ProcessedEvent).where(ProcessedEvent.event_id == "evt-dup"))
    assert len(result.all()) == 1  # idempotent: one record despite two requests


async def test_non_credited_event_creates_no_db_record(webhook_app, db_session):
    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=_fake_event("evt-nc", log_type="payment")), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()
        async with AsyncClient(transport=ASGITransport(app=webhook_app), base_url="http://test") as client:
            response = await client.post("/webhook", content=b"{}", headers={"Digital-Signature": "sig"})

    assert response.status_code == 200
    result = await db_session.exec(select(ProcessedEvent).where(ProcessedEvent.event_id == "evt-nc"))
    assert result.first() is None
