from fastapi import APIRouter, Request
from loguru import logger

from app.adapters.queue import router as queue_router
from app.schemas.health import HealthResponse, RedisStatus, SchedulerStatus
from app.services.scheduler import MAX_CYCLES

router = APIRouter()


async def _ping_redis() -> bool:
    try:
        return await queue_router.broker.ping(timeout=3.0)
    except Exception:
        logger.warning("Redis health check failed")
        return False


@router.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    cycles_completed = getattr(request.app.state, "cycles_completed", 0)
    scheduler_running = getattr(request.app.state, "scheduler_running", False)
    redis_ok = await _ping_redis()

    return HealthResponse(
        status="ok" if redis_ok else "degraded",
        scheduler=SchedulerStatus(
            running=scheduler_running,
            cycles_completed=cycles_completed,
            cycles_remaining=MAX_CYCLES - cycles_completed,
        ),
        redis=RedisStatus(connected=redis_ok),
    )
