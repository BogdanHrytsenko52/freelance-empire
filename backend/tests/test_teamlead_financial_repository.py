from decimal import Decimal
from unittest.mock import patch

import pytest

from companies.models import Company
from finances.models import Transaction
from simulation.repositories import ORMFinancialRepository
from simulation.services import FinancialOperation, FinancialService

pytestmark = pytest.mark.django_db


def operation(company, **overrides):
    return FinancialOperation(
        **{
            "company_identifier": str(company.pk),
            "amount": Decimal("-100.00"),
            "operation_key": "salary:1:1",
            "operation_type": "salary",
            "description": "Salary",
            "game_day": 1,
            **overrides,
        }
    )


@pytest.mark.parametrize(
    "amount", [Decimal("100.25"), Decimal("-100.00"), Decimal("-100001.00")]
)
def test_apply_and_repeat(company, amount):
    service = FinancialService(ORMFinancialRepository())
    command = operation(company, amount=amount)
    assert service.apply(command)
    assert service.apply(command) is False
    company.refresh_from_db()
    assert company.balance == Decimal("100000.00") + amount
    assert Transaction.objects.count() == 1


@pytest.mark.parametrize(
    "change",
    [
        {"amount": Decimal("-1")},
        {"game_day": 2},
        {"description": "other"},
        {"operation_type": "penalty"},
    ],
)
def test_conflicting_replay_rejected(company, change):
    service = FinancialService(ORMFinancialRepository())
    service.apply(operation(company))
    with pytest.raises(ValueError, match="different parameters"):
        service.apply(operation(company, **change))
    company.refresh_from_db()
    assert company.balance == Decimal("99900.00")
    assert Transaction.objects.count() == 1


def test_optional_expense_cannot_overdraw(company):
    service = FinancialService(ORMFinancialRepository(allow_overdraft=False))
    with pytest.raises(ValueError, match="Insufficient"):
        service.apply(operation(company, amount=Decimal("-100001")))
    assert not Transaction.objects.exists()
    company.refresh_from_db()
    assert company.balance == Decimal("100000")


def test_ledger_rolls_back_when_balance_save_fails(company):
    service = FinancialService(ORMFinancialRepository())
    with patch.object(Company, "save", side_effect=RuntimeError):
        with pytest.raises(RuntimeError):
            service.apply(operation(company))
    assert not Transaction.objects.exists()
    company.refresh_from_db()
    assert company.balance == Decimal("100000")
