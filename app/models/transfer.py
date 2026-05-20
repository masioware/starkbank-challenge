from datetime import UTC, datetime

from sqlalchemy import Column
from sqlalchemy import DateTime as SADateTime
from sqlmodel import Field, SQLModel


class TransferRecord(SQLModel, table=True):
    __tablename__ = "transfers"

    id: int | None = Field(default=None, primary_key=True)
    event_id: str = Field(unique=True, index=True)
    stark_transfer_id: str | None = Field(default=None)
    amount: int
    status: str
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(
        sa_column=Column(SADateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC))
    )
