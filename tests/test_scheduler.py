import re
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.scheduler import (
    AMOUNT_MAX_CENTS,
    AMOUNT_MIN_CENTS,
    INVOICES_PER_CYCLE_MAX,
    INVOICES_PER_CYCLE_MIN,
    recipient,
    run_cycle,
)
from tests.conftest import fake_to_thread

CPF_RE = re.compile(r"^\d{3}\.\d{3}\.\d{3}-\d{2}$")


def test_recipient_name_has_at_least_two_words():
    r = recipient()
    assert len(r.name.split()) >= 2


def test_recipient_cpf_has_valid_format():
    r = recipient()
    assert CPF_RE.match(r.tax_id), f"CPF inválido: {r.tax_id}"


def test_recipient_amount_is_in_configured_range():
    amounts = {recipient().amount for _ in range(50)}
    assert all(AMOUNT_MIN_CENTS <= a <= AMOUNT_MAX_CENTS for a in amounts)


def _make_invoice(i):
    m = MagicMock()
    m.id = f"stark-{i}"
    m.name = f"Nome {i}"
    m.tax_id = "000.000.000-00"
    m.amount = 5_000
    return m


async def test_run_cycle_creates_invoices_and_saves(mock_session):
    mock_save = AsyncMock()
    stark_invoices = [_make_invoice(i) for i in range(10)]

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.invoice.create", return_value=stark_invoices):
        await run_cycle(1, save=mock_save)

    mock_save.assert_awaited_once()
    saved = mock_save.call_args.args[0]
    assert INVOICES_PER_CYCLE_MIN <= len(saved) <= INVOICES_PER_CYCLE_MAX


async def test_run_cycle_stamps_cycle_number(mock_session):
    mock_save = AsyncMock()
    stark_invoices = [_make_invoice(i) for i in range(10)]

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.invoice.create", return_value=stark_invoices):
        await run_cycle(4, save=mock_save)

    saved = mock_save.call_args.args[0]
    assert all(inv.cycle == 4 for inv in saved)


async def test_run_cycle_api_failure_does_not_raise():
    mock_save = AsyncMock()

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.invoice.create", side_effect=RuntimeError("API down")):
        await run_cycle(1, save=mock_save)  # must not raise

    mock_save.assert_not_awaited()


async def test_run_cycle_save_failure_does_not_raise():
    mock_save = AsyncMock(side_effect=RuntimeError("DB down"))
    stark_invoices = [_make_invoice(i) for i in range(10)]

    with patch("asyncio.to_thread", new=fake_to_thread), \
         patch("starkbank.invoice.create", return_value=stark_invoices):
        await run_cycle(1, save=mock_save)  # must not raise
