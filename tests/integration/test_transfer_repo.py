import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.models.transfer import TransferRecord
from app.repositories import transfer as repo


async def test_save_creates_record(db_session):
    record = TransferRecord(event_id="evt-1", stark_transfer_id="stark-abc", amount=9_800, status="created")
    await repo.save(record, db_session)

    result = await db_session.exec(select(TransferRecord).where(TransferRecord.event_id == "evt-1"))
    saved = result.first()
    assert saved is not None
    assert saved.stark_transfer_id == "stark-abc"
    assert saved.status == "created"
    assert saved.amount == 9_800


async def test_find_by_event_id_returns_record(db_session):
    record = TransferRecord(event_id="evt-2", amount=5_000, status="error", error_message="timeout")
    await repo.save(record, db_session)

    found = await repo.find_by_event_id("evt-2", db_session)
    assert found is not None
    assert found.status == "error"
    assert found.error_message == "timeout"


async def test_find_by_event_id_missing_returns_none(db_session):
    found = await repo.find_by_event_id("nonexistent", db_session)
    assert found is None


async def test_duplicate_event_id_violates_unique_constraint(session_factory):
    async with session_factory() as s1:
        await repo.save(TransferRecord(event_id="evt-dup", amount=9_800, status="created"), s1)

    async with session_factory() as s2:
        with pytest.raises(IntegrityError):
            await repo.save(TransferRecord(event_id="evt-dup", amount=9_800, status="created"), s2)
        await s2.rollback()
