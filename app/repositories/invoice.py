from datetime import datetime

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import select

from app.adapters.database import async_session
from app.models.invoice import InvoiceRecord
from app.schemas.invoice import Invoice


async def save_invoices(invoices: list[Invoice]) -> None:
    rows = [i.model_dump() for i in invoices]

    async with async_session() as session:
        statement = (
            insert(InvoiceRecord)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["stark_id"])
        )
        await session.execute(statement)
        await session.commit()


async def get_completed_cycles() -> int:
    async with async_session() as session:
        result = await session.exec(select(func.max(InvoiceRecord.cycle)))
        return result.one() or 0


async def get_last_cycle_time(cycle: int) -> datetime | None:
    async with async_session() as session:
        result = await session.exec(
            select(func.max(InvoiceRecord.created_at)).where(InvoiceRecord.cycle == cycle)
        )
        return result.one_or_none()
