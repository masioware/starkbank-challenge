from unittest.mock import AsyncMock, patch

import pytest
from starkbank.error import InvalidSignatureError


async def test_valid_webhook_returns_200(webhook_client):
    with patch("app.services.events.process", new_callable=AsyncMock):
        response = await webhook_client.post(
            "/webhook",
            content=b'{"event": "test"}',
            headers={"Digital-Signature": "valid-sig"},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_invalid_signature_returns_400(webhook_client):
    with patch(
        "app.services.events.process",
        new_callable=AsyncMock,
        side_effect=InvalidSignatureError(),
    ):
        response = await webhook_client.post(
            "/webhook",
            content=b'{"event": "test"}',
            headers={"Digital-Signature": "bad-sig"},
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "invalid signature"


async def test_unexpected_exception_returns_500(webhook_client):
    with patch(
        "app.services.events.process",
        new_callable=AsyncMock,
        side_effect=RuntimeError("unexpected"),
    ):
        response = await webhook_client.post(
            "/webhook",
            content=b'{"event": "test"}',
            headers={"Digital-Signature": "sig"},
        )

    assert response.status_code == 500
    assert response.json()["detail"] == "internal error"
