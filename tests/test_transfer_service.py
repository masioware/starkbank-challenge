from unittest.mock import MagicMock, patch

from app.services.transfer import execute
from tests.conftest import fake_to_thread


async def test_execute_creates_transfer_and_returns_stark_id():
    stark_transfer = MagicMock(id="stark-transfer-abc")

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.transfer.create", return_value=[stark_transfer]):
        result = await execute(9_800)

    assert result == "stark-transfer-abc"


async def test_execute_passes_correct_amount():
    stark_transfer = MagicMock(id="stark-transfer-xyz")
    captured = {}

    def capture_create(transfers):
        captured["amount"] = transfers[0].amount
        return [stark_transfer]

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.transfer.create", side_effect=capture_create):
        await execute(5_000)

    assert captured["amount"] == 5_000
