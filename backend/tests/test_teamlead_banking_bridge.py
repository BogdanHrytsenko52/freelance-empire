from decimal import Decimal

import pytest

from banking.models import Loan, LoanPayment
from finances.models import Transaction
from simulation.banking_bridge import apply_banking_balance_change, principal_parts

pytestmark = pytest.mark.django_db


@pytest.fixture
def loan(company):
    row = Loan.objects.create(
        company=company,
        principal_amount=1000,
        interest_rate=10,
        total_payable=1100,
        remaining_balance=1100,
        term_days=3,
        daily_payment=Decimal("366.67"),
        issued_game_day=1,
        due_game_day=4,
    )
    for i, amount in enumerate(["366.67", "366.67", "366.66"], 1):
        LoanPayment.objects.create(
            loan=row,
            installment_number=i,
            scheduled_game_day=i + 1,
            amount=amount,
            idempotency_key=f"loan_{row.pk}_inst_{i}",
        )
    return row


def test_split_and_idempotency(company, loan):
    apply_banking_balance_change(
        company.pk, Decimal("1000"), "Loan", f"loan_issue_{loan.pk}"
    )
    for payment in loan.payments.all():
        for _ in range(2):
            apply_banking_balance_change(
                company.pk, -payment.amount, "Payment", payment.idempotency_key
            )
    company.refresh_from_db()
    assert company.balance == Decimal("99900")
    assert (
        sum(
            Transaction.objects.filter(type="loan_repayment").values_list(
                "amount", flat=True
            )
        )
        == -1000
    )
    assert (
        sum(
            Transaction.objects.filter(type="loan_interest").values_list(
                "amount", flat=True
            )
        )
        == -100
    )
    assert sum(principal_parts(loan).values()) == 1000


def test_failed_split_is_atomic(company, loan):
    company.balance = Decimal("350")
    company.save()
    payment = loan.payments.first()
    with pytest.raises(ValueError, match="Insufficient"):
        apply_banking_balance_change(
            company.pk, -payment.amount, "Payment", payment.idempotency_key
        )
    assert not Transaction.objects.exists()
    company.refresh_from_db()
    assert company.balance == 350
