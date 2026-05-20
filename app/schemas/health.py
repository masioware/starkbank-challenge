from pydantic import BaseModel


class RedisStatus(BaseModel):
    connected: bool


class SchedulerStatus(BaseModel):
    running: bool
    cycles_completed: int
    cycles_remaining: int


class HealthResponse(BaseModel):
    status: str
    scheduler: SchedulerStatus
    redis: RedisStatus
