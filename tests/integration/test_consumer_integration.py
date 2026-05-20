from unittest.mock import AsyncMock, patch

import pytest
from sqlmodel import select

from app.controllers.consumer import _process_credited
from app.models.transfer import TransferRecord
from app.schemas.invoice import CreditedInvoice


async def test_happy_path_saves_created_record(session_factory, db_session):
    credited = CreditedInvoice(event_id="evt-c1", stark_id="inv-1", amount=10_000, fee=200)

    with patch("app.controllers.consumer.async_session", session_factory), \
         patch("app.controllers.consumer.transfer.execute", new_callable=AsyncMock, return_value="stark-abc"):
        result = await _process_credited(credited)

    assert result is None

    record = await db_session.exec(select(TransferRecord).where(TransferRecord.event_id == "evt-c1"))
    saved = record.first()
    assert saved is not None
    assert saved.status == "created"
    assert saved.stark_transfer_id == "stark-abc"
    assert saved.amount == 9_800  # 10_000 - 200


async def test_duplicate_event_id_is_idempotent(session_factory, db_session):
    credited = CreditedInvoice(event_id="evt-c2", stark_id="inv-2", amount=10_000, fee=200)

    with patch("app.controllers.consumer.async_session", session_factory), \
         patch("app.controllers.consumer.transfer.execute", new_callable=AsyncMock, return_value="stark-xyz"):
        await _process_credited(credited)
        result = await _process_credited(credited)  # second call with same event_id

    assert result is None  # skipped, not sent to DLQ

    records = await db_session.exec(select(TransferRecord).where(TransferRecord.event_id == "evt-c2"))
    all_records = records.all()
    assert len(all_records) == 1
    assert all_records[0].status == "created"


async def test_fee_guard_creates_no_record(session_factory, db_session):
    credited = CreditedInvoice(event_id="evt-c3", stark_id="inv-3", amount=5_000, fee=5_000)

    with patch("app.controllers.consumer.async_session", session_factory), \
         patch("app.controllers.consumer.transfer.execute", new_callable=AsyncMock):
        result = await _process_credited(credited)

    assert result is None

    record = await db_session.exec(select(TransferRecord).where(TransferRecord.event_id == "evt-c3"))
    assert record.first() is None


async def test_all_retries_exhausted_saves_error_record(session_factory, db_session):
    credited = CreditedInvoice(event_id="evt-c4", stark_id="inv-4", amount=10_000, fee=200)

    with patch("app.controllers.consumer.async_session", session_factory), \
         patch("app.controllers.consumer.transfer.execute", new_callable=AsyncMock, side_effect=ConnectionError("timeout")):
        result = await _process_credited(credited)

    assert result is credited  # returned to DLQ

    record = await db_session.exec(select(TransferRecord).where(TransferRecord.event_id == "evt-c4"))
    saved = record.first()
    assert saved is not None
    assert saved.status == "error"
    assert "timeout" in saved.error_message
