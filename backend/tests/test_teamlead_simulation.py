from datetime import timedelta
from decimal import Decimal

import pytest
from django.db.models import F
from django.utils import timezone

from companies.models import Company
from finances.models import Transaction
from simulation.calendar import (
    company_game_day,
    current_game_day,
    get_clock,
    pending_game_days,
)
from simulation.engine import SimulationEngine
from simulation.models import GameClock, GameDayRun
from simulation.services import SimulationIntegrationBlockedError

pytestmark = pytest.mark.django_db(transaction=True)


class BalanceAdapter:
    def __init__(self, company, error=None):
        self.company = company
        self.error = error

    def process_day(self, *, game_day):
        Company.objects.filter(pk=self.company.pk).update(balance=F("balance") - 100)
        Transaction.objects.create(
            company=self.company,
            amount=-100,
            type="salary",
            game_day=game_day,
            idempotency_key=f"test:{game_day}",
        )
        if self.error:
            raise self.error("secret-must-not-be-persisted")
        return 1


@pytest.mark.parametrize("hours", [0, 0.5, 1, 3])
def test_clock_only_processes_elapsed_days(hours):
    start = timezone.now()
    clock = get_clock(now=start)
    now = start + timedelta(hours=hours)
    assert current_game_day(clock, now=now) == int(hours) + 1
    assert list(pending_game_days(clock, now=now)) == list(range(1, int(hours) + 1))


@pytest.mark.parametrize(
    "error,status",
    [(RuntimeError, "failed"), (SimulationIntegrationBlockedError, "blocked")],
)
def test_failed_day_rolls_back_and_can_retry(company, error, status):
    start = timezone.now()
    clock = get_clock(now=start)
    now = start + timedelta(hours=1)
    engine = SimulationEngine(BalanceAdapter(company, error))
    if error is RuntimeError:
        with pytest.raises(RuntimeError):
            engine.process_pending_days(now=now)
    else:
        assert engine.process_pending_days(now=now).blocked_day == 1
    company.refresh_from_db()
    clock.refresh_from_db()
    assert company.balance == Decimal("100000.00")
    assert clock.last_processed_day == 0
    assert not Transaction.objects.exists()
    run = GameDayRun.objects.get(game_day=1)
    assert run.status == status
    assert run.attempts == 1
    assert run.completed_at is not None
    assert "secret" not in run.detail
    cycle = run.cycle_id
    assert (
        SimulationEngine(BalanceAdapter(company))
        .process_pending_days(now=now)
        .processed_days
        == 1
    )
    run.refresh_from_db()
    assert run.attempts == 2
    assert run.cycle_id != cycle
    assert run.status == "completed"
    company.refresh_from_db()
    assert company.balance == Decimal("99900.00")
    assert Transaction.objects.count() == 1


def test_catchup_and_repeat(company):
    start = timezone.now()
    clock = get_clock(now=start)
    engine = SimulationEngine(BalanceAdapter(company))
    now = start + timedelta(hours=3)
    assert engine.process_pending_days(now=now, max_days=2).processed_days == 2
    assert engine.process_pending_days(now=now).processed_days == 1
    assert engine.process_pending_days(now=now).processed_days == 0
    company.refresh_from_db()
    clock.refresh_from_db()
    assert company.balance == Decimal("99700.00")
    assert clock.last_processed_day == 3
    assert Transaction.objects.count() == 3


def test_no_skipping_days(company):
    clock = get_clock()
    with pytest.raises(ValueError, match="chronological"):
        SimulationEngine(BalanceAdapter(company))._process_day(clock=clock, game_day=2)
    assert not Transaction.objects.exists()


def test_dry_run_does_not_create_clock():
    assert SimulationEngine().process_pending_days(dry_run=True).processed_days == 0
    assert not GameClock.objects.exists()


def test_game_state_uses_global_clock(auth_client):
    clock = get_clock(now=timezone.now() - timedelta(hours=2, minutes=10))
    response = auth_client.get("/api/game/state/")
    assert response.status_code == 200
    assert response.data["game_day"] == 3
    assert response.data["last_processed_day"] == 0
    clock.refresh_from_db()
    assert clock.last_processed_day == 0


def test_game_state_exposes_company_day_without_resetting_global_clock(
    auth_client, company
):
    now = timezone.now()
    clock = get_clock(now=now - timedelta(hours=34))
    company.created_at = now
    company.save(update_fields=["created_at"])

    response = auth_client.get("/api/game/state/")

    assert response.data["game_day"] == 35
    assert response.data["company_game_day"] == 1
    assert company_game_day(clock, company, now=now) == 1


@pytest.mark.parametrize("hours", [-2, 0, 1, 5])
def test_banking_uses_global_clock(company, auth_client, hours):
    from banking.models import Loan
    from common.integrations import get_current_game_day

    get_clock(now=timezone.now() - timedelta(hours=hours))
    expected = max(0, hours) + 1
    assert get_current_game_day() == expected
    response = auth_client.post(
        "/api/banking/loans/apply/",
        {
            "amount": "5000.00",
            "term_days": 5,
            "current_game_day": 999,
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    loan = Loan.objects.get(company=company)
    assert loan.issued_game_day == expected
    assert loan.due_game_day == expected + 5
    assert GameClock.objects.count() == 1
