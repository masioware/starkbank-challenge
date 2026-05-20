from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from starkbank.error import InputErrors as StarkInputError

from app.controllers.consumer import _process_credited
from app.models.transfer import TransferRecord
from app.schemas.invoice import CreditedInvoice


@pytest.fixture
def credited():
    return CreditedInvoice(
        event_id="evt-123",
        stark_id="inv-456",
        amount=10_000,
        fee=200,
    )


@pytest.fixture
def mock_session():
    return AsyncMock()


@pytest.fixture
def session_factory(mock_session):
    @asynccontextmanager
    async def _factory():
        yield mock_session

    return _factory


def _patch_deps(session_factory, find_return=None, execute_return="stark-abc"):
    return (
        patch("app.controllers.consumer.async_session", session_factory),
        patch("app.controllers.consumer.transfer_repo.find_by_event_id", new_callable=AsyncMock, return_value=find_return),
        patch("app.controllers.consumer.transfer_repo.save", new_callable=AsyncMock),
        patch("app.controllers.consumer.transfer.execute", new_callable=AsyncMock, return_value=execute_return),
    )


async def test_happy_path_returns_none_and_saves_created(credited, session_factory):
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory)
    with find_p, repo_find_p as mock_find, repo_save_p as mock_save, exec_p as mock_exec:
        result = await _process_credited(credited)

    assert result is None
    mock_exec.assert_awaited_once_with(9_800)
    saved: TransferRecord = mock_save.call_args.args[0]
    assert saved.status == "created"
    assert saved.stark_transfer_id == "stark-abc"
    assert saved.event_id == "evt-123"


async def test_fee_equal_to_amount_discards(session_factory):
    credited = CreditedInvoice(event_id="evt-1", stark_id="inv-1", amount=5_000, fee=5_000)
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory)
    with find_p, repo_find_p, repo_save_p as mock_save, exec_p as mock_exec:
        result = await _process_credited(credited)

    assert result is None
    mock_exec.assert_not_awaited()
    mock_save.assert_not_awaited()


async def test_fee_greater_than_amount_discards(session_factory):
    credited = CreditedInvoice(event_id="evt-1", stark_id="inv-1", amount=100, fee=200)
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory)
    with find_p, repo_find_p, repo_save_p as mock_save, exec_p as mock_exec:
        result = await _process_credited(credited)

    assert result is None
    mock_exec.assert_not_awaited()


async def test_already_processed_skips(credited, session_factory):
    existing = MagicMock(status="created")
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory, find_return=existing)
    with find_p, repo_find_p, repo_save_p as mock_save, exec_p as mock_exec:
        result = await _process_credited(credited)

    assert result is None
    mock_exec.assert_not_awaited()
    mock_save.assert_not_awaited()


async def test_transient_error_retries_three_times(credited, session_factory):
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory)
    with find_p, repo_find_p, repo_save_p as mock_save, exec_p as mock_exec:
        mock_exec.side_effect = ConnectionError("timeout")

        result = await _process_credited(credited)

    assert result is credited  # goes to DLQ
    assert mock_exec.await_count == 3
    saved: TransferRecord = mock_save.call_args.args[0]
    assert saved.status == "error"


async def test_permanent_error_breaks_immediately(credited, session_factory):
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory)
    with find_p, repo_find_p, repo_save_p as mock_save, exec_p as mock_exec:
        mock_exec.side_effect = StarkInputError([{"code": "invalidAmount", "message": "bad"}])

        result = await _process_credited(credited)

    assert result is credited  # goes to DLQ
    assert mock_exec.await_count == 1  # no retry
    saved: TransferRecord = mock_save.call_args.args[0]
    assert saved.status == "error"


async def test_success_on_second_attempt(credited, session_factory):
    find_p, repo_find_p, repo_save_p, exec_p = _patch_deps(session_factory)
    with find_p, repo_find_p, repo_save_p as mock_save, exec_p as mock_exec:
        mock_exec.side_effect = [ConnectionError("timeout"), "stark-retry-ok"]

        result = await _process_credited(credited)

    assert result is None
    assert mock_exec.await_count == 2
    saved: TransferRecord = mock_save.call_args.args[0]
    assert saved.status == "created"
    assert saved.stark_transfer_id == "stark-retry-ok"
