from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.exc import IntegrityError
from starkbank.error import InvalidSignatureError

from app.adapters.queue import STREAM
from app.schemas.invoice import CreditedInvoice
from app.services.events import process
from tests.conftest import fake_to_thread, make_stark_event


@pytest.fixture
def event():
    return make_stark_event(event_id="evt-1", amount=10_000, fee=200)


async def test_credited_invoice_publishes_then_marks_processed(event, mock_session):
    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=event), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()

        await process("body", "sig", mock_session)

        # publish must come BEFORE mark_processed
        mock_router.broker.publish.assert_awaited_once()
        call = mock_router.broker.publish.call_args
        published: CreditedInvoice = call.args[0]
        assert published.event_id == "evt-1"
        assert published.amount == 10_000
        assert published.fee == 200
        assert call.kwargs["stream"] == STREAM

        mock_session.add.assert_called_once()
        mock_session.commit.assert_awaited_once()


async def test_non_invoice_subscription_is_ignored(mock_session):
    event = make_stark_event(subscription="transfer", log_type="created")

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=event), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()

        await process("body", "sig", mock_session)

        mock_router.broker.publish.assert_not_awaited()
        mock_session.add.assert_not_called()


async def test_invoice_not_credited_is_ignored(mock_session):
    event = make_stark_event(subscription="invoice", log_type="created")

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=event), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()

        await process("body", "sig", mock_session)

        mock_router.broker.publish.assert_not_awaited()
        mock_session.add.assert_not_called()


async def test_duplicate_event_does_not_crash(event, mock_session):
    mock_session.commit.side_effect = IntegrityError("", {}, Exception())

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=event), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock()

        await process("body", "sig", mock_session)  # must not raise

        # publish still happened before the duplicate was detected
        mock_router.broker.publish.assert_awaited_once()


async def test_publish_failure_prevents_mark_processed(event, mock_session):
    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", return_value=event), \
         patch("app.services.events.stream_router") as mock_router:
        mock_router.broker.publish = AsyncMock(side_effect=RuntimeError("Redis down"))

        with pytest.raises(RuntimeError):
            await process("body", "sig", mock_session)

        mock_session.add.assert_not_called()


async def test_invalid_signature_propagates(mock_session):
    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.event.parse", side_effect=InvalidSignatureError()):
        with pytest.raises(InvalidSignatureError):
            await process("body", "bad-sig", mock_session)
