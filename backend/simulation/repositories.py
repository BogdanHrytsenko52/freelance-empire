"""ORM financial adapter; the existing Transaction remains the sole ledger."""

from decimal import Decimal

from django.db import transaction
from django.db.models import F

from companies.models import Company
from finances.models import Transaction, TransactionType

from .economy import money


class ORMFinancialRepository:
    def __init__(self, *, allow_overdraft=True):
        self.allow_overdraft = allow_overdraft

    def apply_transaction(
        self,
        *,
        company_identifier,
        amount,
        operation_key,
        operation_type,
        description,
        game_day,
    ):
        if not isinstance(amount, Decimal) or not amount.is_finite():
            raise ValueError("Amount must be a finite Decimal.")
        amount = money(amount)
        if not amount or abs(amount) >= Decimal("10000000000"):
            raise ValueError("Amount is zero or exceeds ledger precision.")
        if not operation_key or len(operation_key) > 128:
            raise ValueError("Operation key must contain 1..128 characters.")
        if operation_type not in TransactionType.values or len(description) > 255:
            raise ValueError("Invalid transaction type or description.")
        if isinstance(game_day, bool) or not isinstance(game_day, int) or game_day < 1:
            raise ValueError("Game day must be a positive integer.")
        company_id = int(company_identifier)
        with transaction.atomic():
            # Acquire the writer lock before the idempotency lookup on SQLite.
            if not Company.objects.filter(pk=company_id).update(balance=F("balance")):
                raise Company.DoesNotExist
            existing = Transaction.objects.filter(idempotency_key=operation_key).first()
            if existing is not None:
                if (
                    existing.company_id,
                    existing.amount,
                    existing.type,
                    existing.description,
                    existing.game_day,
                ) != (company_id, amount, operation_type, description, game_day):
                    raise ValueError(
                        "Idempotency key reused with different parameters."
                    )
                return False
            company = Company.objects.select_for_update().get(pk=company_id)
            balance = money(company.balance + amount)
            if abs(balance) >= Decimal("10000000000"):
                raise ValueError("Balance exceeds database precision.")
            if amount < 0 and balance < 0 and not self.allow_overdraft:
                raise ValueError("Insufficient funds.")
            Transaction.objects.create(
                company=company,
                amount=amount,
                idempotency_key=operation_key,
                type=operation_type,
                description=description,
                game_day=game_day,
            )
            company.balance = balance
            company.save(update_fields=["balance"])
            return True


def record_financial_transaction(
    *, company, amount, type, description, game_day, idempotency_key
):
    """Integration entry point for existing project/event service signatures."""
    from .services import FinancialOperation, FinancialService

    if not amount:
        return None
    FinancialService(ORMFinancialRepository()).apply(
        FinancialOperation(
            idempotency_key,
            str(company.pk),
            game_day,
            type,
            amount,
            description,
        )
    )
    # Preserve unsaved reputation/progression edits in the caller's instance.
    company.refresh_from_db(fields=["balance"])
    return Transaction.objects.get(idempotency_key=idempotency_key)
