import random
from decimal import Decimal

from django.core.cache import cache

from companies.models import Company
from simulation.calendar import current_game_day, get_clock

NPC_USERNAME_PREFIX = "npc_company_"
CACHE_KEY = "leaderboard:npc_last_drift_day"
MIN_NPC_BALANCE = Decimal("150000.00")


def drift_npc_companies() -> None:
    """Раз на новий ігровий день злегка оновлює показники NPC-компаній"""
    today = current_game_day(get_clock())
    last_day = cache.get(CACHE_KEY)

    if last_day == today:
        return

    npc_companies = list(
        Company.objects.filter(owner__username__startswith=NPC_USERNAME_PREFIX)
    )
    if not npc_companies:
        return

    for comp in npc_companies:
        balance_delta = Decimal(random.randint(-12000, 32000)).quantize(Decimal("0.01"))
        comp.balance = max(MIN_NPC_BALANCE, comp.balance + balance_delta)

        if random.random() < 0.35:
            comp.completed_contracts += 1

        if random.random() < 0.30:
            rep_delta = random.choice([-1, 1, 1, 2])
            comp.reputation = max(65, min(100, comp.reputation + rep_delta))

    Company.objects.bulk_update(
        npc_companies,
        ["balance", "completed_contracts", "reputation"],
    )
    cache.set(CACHE_KEY, today, timeout=None)
