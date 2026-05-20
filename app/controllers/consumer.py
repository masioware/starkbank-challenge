from faststream.redis import RedisRouter, StreamSub
from loguru import logger
from starkbank.error import InputErrors as StarkInputError

from app.adapters.database import async_session
from app.adapters.queue import DLQ, GROUP, STREAM
from app.models.transfer import TransferRecord
from app.repositories import transfer as transfer_repo
from app.schemas.invoice import CreditedInvoice
from app.services import transfer

MAX_RETRIES = 3

router = RedisRouter()


async def _process_credited(credited: CreditedInvoice) -> CreditedInvoice | None:
    net_amount = credited.amount - credited.fee

    if net_amount <= 0:
        logger.warning(
            "event_id={} fee={} >= amount={}, discarding",
            credited.event_id, credited.fee, credited.amount,
        )
        return None

    async with async_session() as session:
        existing = await transfer_repo.find_by_event_id(credited.event_id, session)
        if existing:
            logger.info(
                "event_id={} already processed status={}, skipping",
                credited.event_id, existing.status,
            )
            return None

    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            stark_id = await transfer.execute(net_amount)
            async with async_session() as session:
                await transfer_repo.save(
                    TransferRecord(
                        event_id=credited.event_id,
                        stark_transfer_id=stark_id,
                        amount=net_amount,
                        status="created",
                    ),
                    session,
                )
            logger.info("event_id={} transfer created amount={}", credited.event_id, net_amount)
            return None
        except StarkInputError as exc:
            last_error = exc
            logger.error(
                "event_id={} permanent error, skipping retries: {}",
                credited.event_id, exc,
            )
            break
        except Exception as exc:
            last_error = exc
            logger.warning(
                "event_id={} attempt={}/{} transient error: {}",
                credited.event_id, attempt, MAX_RETRIES, exc,
            )

    async with async_session() as session:
        await transfer_repo.save(
            TransferRecord(
                event_id=credited.event_id,
                amount=net_amount,
                status="error",
                error_message=str(last_error),
            ),
            session,
        )
    logger.error("event_id={} exhausted retries, moving to DLQ", credited.event_id)
    return credited


@router.subscriber(stream=StreamSub(STREAM, group=GROUP, consumer="worker-1"))
@router.publisher(DLQ)
async def handle_credited(credited: CreditedInvoice) -> CreditedInvoice | None:
    return await _process_credited(credited)
