from decimal import Decimal

from django.apps import apps
from django.conf import settings
from django.db import transaction

from simulation.calendar import current_game_day, get_clock
from simulation.services import GameDataAdapter


def get_current_game_day() -> int:
    return current_game_day(get_clock())


def get_company_model():
    model_path = getattr(settings, "GAME_COMPANY_MODEL", "companies.Company")
    return apps.get_model(model_path)


def get_transaction_model():
    model_path = getattr(settings, "GAME_TRANSACTION_MODEL", None)
    return apps.get_model(model_path) if model_path else None


def get_user_company(user):
    company_model = get_company_model()
    return company_model.objects.filter(owner=user).first()


@transaction.atomic
def apply_company_balance_change(
    company_id: int, amount: Decimal, reason: str, reference_key: str
):
    from simulation.banking_bridge import apply_banking_balance_change

    return apply_banking_balance_change(
        company_id=company_id,
        amount=amount,
        reason=reason,
        reference_key=reference_key,
    )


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
        company_model = get_company_model()
        return company_model.objects.count()
