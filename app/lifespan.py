from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from functools import partial

from fastapi import FastAPI
from loguru import logger
from redis.asyncio import Redis as RedisClient

from app.adapters.database import engine
from app.adapters.starkbank import init_starkbank
from app.repositories.invoice import get_completed_cycles, get_last_cycle_time, save_invoices
from app.services.scheduler import CYCLE_INTERVAL_SECONDS, MAX_CYCLES, run_cycle
from app.utils.environment import settings
from app.utils.logging import configure_logging

_cycle_runner = partial(run_cycle, save=save_invoices)


async def _check_redis(url: str) -> None:
    client = RedisClient.from_url(url)
    try:
        if not await client.ping():
            raise RuntimeError("Redis ping returned false")
    finally:
        await client.aclose()


async def _scheduler_loop(app: FastAPI) -> None:
    completed = await get_completed_cycles()
    app.state.cycles_completed = completed

    if completed >= MAX_CYCLES:
        app.state.scheduler_running = False
        return

    if completed > 0:
        last_time = await get_last_cycle_time(completed)
        if last_time is None:
            logger.warning("cycle={} completed but no invoices found in DB, resuming immediately", completed)
        else:
            next_time = last_time + timedelta(seconds=CYCLE_INTERVAL_SECONDS)
            wait = (next_time - datetime.now(UTC)).total_seconds()
            if wait > 0:
                logger.info("scheduler resuming in {:.0f}s (cycle {}/{} done)", wait, completed, MAX_CYCLES)
                await asyncio.sleep(wait)

    for cycle in range(completed + 1, MAX_CYCLES + 1):
        await _cycle_runner(cycle)
        app.state.cycles_completed = cycle
        if cycle < MAX_CYCLES:
            await asyncio.sleep(CYCLE_INTERVAL_SECONDS)

    app.state.scheduler_running = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(dev=settings.log_dev)
    init_starkbank()

    await _check_redis(settings.redis_url)

    app.state.cycles_completed = 0
    app.state.scheduler_running = True

    scheduler_task = asyncio.create_task(_scheduler_loop(app))

    try:
        yield
    finally:
        scheduler_task.cancel()
        app.state.scheduler_running = False
        await engine.dispose()
