from decimal import Decimal

from django.apps import apps
from django.conf import settings
from django.db import transaction
from simulation.services import GameDataAdapter
from simulation.models import GameClock


def get_current_game_day() -> int:
    clock = GameClock.objects.filter(singleton_id=1).first()
    if not clock:
        return 1
    return max(1, clock.last_processed_day)

def get_company_model():
    model_path = getattr(settings, "GAME_COMPANY_MODEL", "companies.Company")
    return apps.get_model(model_path)


def get_transaction_model():
    model_path = getattr(settings, "GAME_TRANSACTION_MODEL", None)
    return apps.get_model(model_path) if model_path else None


def get_user_company(user):
    Company = get_company_model()
    return Company.objects.filter(owner=user).first()


@transaction.atomic
def apply_company_balance_change(
    company_id: int, amount: Decimal, reason: str, reference_key: str
):
    Company = get_company_model()
    company = Company.objects.select_for_update().get(pk=company_id)

    new_balance = company.balance + amount
    if amount < Decimal("0.00") and new_balance < Decimal("0.00"):
        raise ValueError("Недостатньо коштів на балансі компанії.")

    company.balance = new_balance
    company.save(update_fields=["balance"])

    TxModel = get_transaction_model()
    if TxModel is not None:
        TxModel.objects.create(
            company=company,
            amount=amount,
            description=f"[{reference_key}] {reason}",
        )

    return company


def on_game_day_advanced(new_game_day: int) -> dict:
    from banking.services import process_loan_payments_for_day
    from competitors.services import process_competitors_game_day
    from market.services import update_market_for_day

    market_snapshot = update_market_for_day(game_day=new_game_day)
    demand_index = getattr(market_snapshot, "demand_index", Decimal("1.00"))

    competitors_summary = process_competitors_game_day(
        game_day=new_game_day,
        demand_multiplier=demand_index,
    )
    banking_summary = process_loan_payments_for_day(game_day=new_game_day)

    return {
        "game_day": new_game_day,
        "market_snapshot_id": getattr(market_snapshot, "pk", None),
        "demand_index": demand_index,
        "competitors": competitors_summary,
        "banking": banking_summary,
    }


class EmpireGameDataAdapter(GameDataAdapter):
    def process_day(self, *, game_day: int) -> int:
        on_game_day_advanced(new_game_day=game_day)
        Company = get_company_model()
        return Company.objects.count()