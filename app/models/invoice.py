from datetime import UTC, datetime

from sqlalchemy import Column
from sqlalchemy import DateTime as SADateTime
from sqlmodel import Field, SQLModel


class InvoiceRecord(SQLModel, table=True):
    __tablename__ = "invoices"

    id: int | None = Field(default=None, primary_key=True)
    stark_id: str = Field(unique=True, index=True)
    name: str
    tax_id: str
    amount: int
    cycle: int
    status: str = "created"
    created_at: datetime = Field(
        sa_column=Column(
            SADateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(UTC),
        )
    )
