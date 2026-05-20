from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.transfer import TransferRecord


async def find_by_event_id(event_id: str, session: AsyncSession) -> TransferRecord | None:
    result = await session.exec(select(TransferRecord).where(TransferRecord.event_id == event_id))
    return result.first()


async def save(record: TransferRecord, session: AsyncSession) -> None:
    session.add(record)
    await session.commit()
