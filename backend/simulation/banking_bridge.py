"""Ledger integration only; banking owns eligibility, schedules and repayment rules."""

from decimal import Decimal

from django.db import transaction
from django.db.models import F

from banking.models import Loan, LoanPayment
from companies.models import Company

from .calendar import current_game_day, get_clock
from .context import processing_day
from .economy import money
from .repositories import ORMFinancialRepository
from .services import FinancialOperation, FinancialService


def principal_parts(loan):
    """Allocate principal proportionally; final installment absorbs cent rounding."""
    payments = list(loan.payments.order_by("installment_number"))
    parts = {}
    allocated = Decimal("0")
    for index, payment in enumerate(payments):
        principal = (
            loan.principal_amount - allocated
            if index == len(payments) - 1
            else money(payment.amount * loan.principal_amount / loan.total_payable)
        )
        parts[payment.pk] = principal
        allocated += principal
    return parts


@transaction.atomic
def apply_banking_balance_change(company_id, amount, reason, reference_key):
    Company.objects.filter(pk=company_id).update(balance=F("balance"))
    company = Company.objects.get(pk=company_id)
    day = processing_day.get() or current_game_day(get_clock())
    if reference_key.startswith("loan_issue_"):
        loan = Loan.objects.get(
            pk=int(reference_key.removeprefix("loan_issue_")), company_id=company_id
        )
        if amount != loan.principal_amount:
            raise ValueError("Loan disbursement differs from its principal.")
        entries = [("loan_disbursement", amount)]
    else:
        if reference_key.startswith("loan_early_repay_"):
            loan = Loan.objects.get(
                pk=int(reference_key.removeprefix("loan_early_repay_")),
                company_id=company_id,
            )
            payments = list(loan.payments.filter(status__in=["pending", "overdue"]))
        else:
            payment = LoanPayment.objects.select_related("loan").get(
                idempotency_key=reference_key, loan__company_id=company_id
            )
            loan, payments = payment.loan, [payment]
        total = sum((p.amount + p.penalty_amount for p in payments), Decimal("0"))
        if amount != -total:
            raise ValueError("Loan repayment differs from its schedule.")
        parts = principal_parts(loan)
        principal = sum((parts[p.pk] for p in payments), Decimal("0"))
        entries = [
            ("loan_repayment", -principal),
            ("loan_interest", -(total - principal)),
        ]
    # Both entries share this transaction, so a failed second debit rolls back
    # the first. Replays are checked before affordability in the repository.
    service = FinancialService(ORMFinancialRepository(allow_overdraft=False))
    for kind, value in entries:
        if value:
            service.apply(
                FinancialOperation(
                    f"{reference_key}:{kind}",
                    str(company_id),
                    day,
                    kind,
                    money(value),
                    reason[:255],
                )
            )
    company.refresh_from_db()
    return company
