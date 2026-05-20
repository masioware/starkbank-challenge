from unittest.mock import AsyncMock, patch

from app.services.scheduler import MAX_CYCLES


async def test_redis_connected_returns_ok_status(health_client):
    with patch("app.controllers.health.queue_router") as mock_router:
        mock_router.broker.ping = AsyncMock(return_value=True)

        response = await health_client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["redis"]["connected"] is True


async def test_redis_down_returns_degraded_status(health_client):
    with patch("app.controllers.health.queue_router") as mock_router:
        mock_router.broker.ping = AsyncMock(side_effect=ConnectionError("Redis down"))

        response = await health_client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["redis"]["connected"] is False


async def test_scheduler_state_is_reflected(health_client, health_test_app):
    health_test_app.state.cycles_completed = 5
    health_test_app.state.scheduler_running = False

    with patch("app.controllers.health.queue_router") as mock_router:
        mock_router.broker.ping = AsyncMock(return_value=True)

        response = await health_client.get("/health")

    scheduler = response.json()["scheduler"]
    assert scheduler["cycles_completed"] == 5
    assert scheduler["cycles_remaining"] == MAX_CYCLES - 5
    assert scheduler["running"] is False
