import asyncio
import random
from collections.abc import Awaitable, Callable

import starkbank
from faker import Faker
from loguru import logger

from app.schemas.invoice import Invoice
from app.schemas.recipient import Recipient

MAX_CYCLES = 8
CYCLE_INTERVAL_SECONDS = 3 * 3600

INVOICES_PER_CYCLE_MIN = 8
INVOICES_PER_CYCLE_MAX = 12

AMOUNT_MIN_CENTS = 1_000    # R$ 10,00
AMOUNT_MAX_CENTS = 100_000  # R$ 1.000,00

_faker = Faker("pt_BR")


def recipient() -> Recipient:
    return Recipient(
        name=_faker.name(),
        tax_id=_faker.cpf(),
        amount=random.randint(AMOUNT_MIN_CENTS, AMOUNT_MAX_CENTS),
    )


async def _create_invoices(recipients: list[Recipient], cycle: int) -> list[Invoice]:
    drafts = [starkbank.Invoice(name=r.name, tax_id=r.tax_id, amount=r.amount) for r in recipients]
    raw = await asyncio.to_thread(starkbank.invoice.create, drafts)
    return [Invoice(stark_id=r.id, name=r.name, tax_id=r.tax_id, amount=r.amount, cycle=cycle) for r in raw]


async def run_cycle(cycle: int, *, save: Callable[[list[Invoice]], Awaitable[None]]) -> None:
    count = random.randint(INVOICES_PER_CYCLE_MIN, INVOICES_PER_CYCLE_MAX)
    recipients = [recipient() for _ in range(count)]

    try:
        invoices = await _create_invoices(recipients, cycle)
    except Exception:
        return logger.exception("cycle={} failed to emit invoices", cycle)

    try:
        await save(invoices)
    except Exception:
        logger.exception("cycle={} failed to persist invoices", cycle)
        return

    for invoice in invoices:
        logger.info("cycle={} stark_id={} amount={}", cycle, invoice.stark_id, invoice.amount)
    logger.info("cycle={} completed total={}", cycle, len(invoices))
