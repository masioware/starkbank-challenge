from datetime import datetime
from unittest.mock import patch

import pytest
from sqlmodel import select

from app.models.invoice import InvoiceRecord
from app.schemas.invoice import Invoice


def _invoices(cycle: int, prefix: str = "", count: int = 3) -> list[Invoice]:
    return [
        Invoice(stark_id=f"{prefix}{i}", name=f"Nome {i}", tax_id="000.000.000-00", amount=5_000, cycle=cycle)
        for i in range(count)
    ]


async def test_save_persists_rows(session_factory, db_session):
    with patch("app.repositories.invoice.async_session", session_factory):
        from app.repositories import invoice as repo
        await repo.save_invoices(_invoices(cycle=1, prefix="a-"))

    result = await db_session.exec(select(InvoiceRecord))
    rows = result.all()
    assert len(rows) == 3
    assert {r.stark_id for r in rows} == {"a-0", "a-1", "a-2"}


async def test_save_on_conflict_does_nothing(session_factory, db_session):
    invoices = _invoices(cycle=1, prefix="b-")
    with patch("app.repositories.invoice.async_session", session_factory):
        from app.repositories import invoice as repo
        await repo.save_invoices(invoices)
        await repo.save_invoices(invoices)  # duplicate insert

    result = await db_session.exec(select(InvoiceRecord))
    assert len(result.all()) == 3  # no duplicate rows


async def test_get_completed_cycles_returns_max(session_factory):
    with patch("app.repositories.invoice.async_session", session_factory):
        from app.repositories import invoice as repo
        await repo.save_invoices(_invoices(cycle=1, prefix="c1-"))
        await repo.save_invoices(_invoices(cycle=3, prefix="c3-"))
        result = await repo.get_completed_cycles()

    assert result == 3


async def test_get_completed_cycles_empty_returns_zero(session_factory):
    with patch("app.repositories.invoice.async_session", session_factory):
        from app.repositories import invoice as repo
        result = await repo.get_completed_cycles()

    assert result == 0


async def test_get_last_cycle_time_returns_aware_datetime(session_factory):
    with patch("app.repositories.invoice.async_session", session_factory):
        from app.repositories import invoice as repo
        await repo.save_invoices(_invoices(cycle=2, prefix="t-"))
        result = await repo.get_last_cycle_time(2)

    assert isinstance(result, datetime)
    assert result.tzinfo is not None


async def test_get_last_cycle_time_missing_cycle_returns_none(session_factory):
    with patch("app.repositories.invoice.async_session", session_factory):
        from app.repositories import invoice as repo
        result = await repo.get_last_cycle_time(99)

    assert result is None
