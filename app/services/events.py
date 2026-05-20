import asyncio

import starkbank
from loguru import logger
from sqlalchemy.exc import IntegrityError
from sqlmodel.ext.asyncio.session import AsyncSession

from app.adapters.queue import STREAM
from app.adapters.queue import router as stream_router
from app.models.processed_event import ProcessedEvent
from app.schemas.invoice import CreditedInvoice


async def _mark_processed(event_id: str, session: AsyncSession) -> None:
    session.add(ProcessedEvent(event_id=event_id))
    await session.commit()


async def process(body: str, signature: str, session: AsyncSession) -> None:
    event = await asyncio.to_thread(starkbank.event.parse, body, signature)

    if event.subscription != "invoice" or event.log.type != "credited":
        logger.debug(
            "event_id={} subscription={} type={} ignored",
            event.id, event.subscription, event.log.type,
        )
        return

    invoice = event.log.invoice
    credited = CreditedInvoice(
        event_id=event.id,
        stark_id=invoice.id,
        amount=invoice.amount,
        fee=invoice.fee,
    )

    # Publish before marking processed: if publish fails the webhook can be
    # retried and will publish again. If we marked first and publish failed,
    # the event would be silently lost.
    await stream_router.broker.publish(credited, stream=STREAM)

    try:
        await _mark_processed(credited.event_id, session)
    except IntegrityError:
        # Race condition: duplicate webhook delivered concurrently.
        # Message was published twice, but the transfer consumer is idempotent.
        logger.info("event_id={} duplicate webhook, consumer will deduplicate", credited.event_id)
        return

    logger.info("event_id={} queued for transfer", credited.event_id)
