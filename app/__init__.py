from fastapi import FastAPI

from app.adapters import queue
from app.controllers import consumer, health, webhook
from app.lifespan import lifespan

def create_app() -> FastAPI:

    app = FastAPI(lifespan=lifespan)

    app.include_router(health.router)
    app.include_router(webhook.router)
    app.include_router(queue.router)

    queue.include_router(consumer.router)

    return app
