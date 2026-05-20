from faststream.redis import RedisRouter as RedisSubRouter
from faststream.redis.fastapi import RedisRouter

from app.utils.environment import settings

STREAM = "invoice:credited"
DLQ = "invoice:credited:dlq"
GROUP = "transfer-workers"


router = RedisRouter(settings.redis_url)


def include_router(sub_router: RedisSubRouter) -> None:
    router.include_router(sub_router)
