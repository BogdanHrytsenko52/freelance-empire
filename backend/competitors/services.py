import random
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from .models import CompetitorCompany, CompetitorDayLog, CompetitorSpecialization

PREFIXES = [
    "Nova",
    "Apex",
    "Quantum",
    "Cyber",
    "Pixel",
    "Vertex",
    "Cloud",
    "Vektor",
    "Delta",
    "Orion",
    "Pulse",
    "Nexus",
    "Alpha",
    "Zenith",
    "Core",
    "Byte",
    "Logic",
    "Forge",
    "Spark",
    "Horizon",
    "Stratos",
    "Aether",
    "Kinetix",
    "Nebula",
    "Titan",
    "Echo",
    "Prism",
    "Solis",
    "Omni",
    "Vertexa",
]
SUFFIXES = [
    "Labs",
    "Studio",
    "Systems",
    "Digital",
    "Tech",
    "Works",
    "Group",
    "Interactive",
    "Solutions",
    "Dynamics",
    "Soft",
    "Dev",
]


@transaction.atomic
def seed_competitors(
    count: int = 25, rng: random.Random | None = None
) -> list[CompetitorCompany]:
    if not (20 <= count <= 30):
        raise ValueError("Кількість NPC-компаній має бути в межах від 20 до 30.")

    rng = rng or random.Random()
    specs = [choice[0] for choice in CompetitorSpecialization.choices]
    existing_names = set(CompetitorCompany.objects.values_list("name", flat=True))

    created = []
    attempts = 0
    while len(created) < count and attempts < count * 20:
        attempts += 1
        name = f"{rng.choice(PREFIXES)} {rng.choice(SUFFIXES)}"
        if name in existing_names:
            continue
        existing_names.add(name)

        level = rng.randint(1, 5)
        reputation = rng.randint(5, 35) + (level - 1) * 8
        reputation = min(reputation, 100)
        balance = Decimal(rng.randint(25000, 120000)) + Decimal(level * 15000)
        contracts = rng.randint(0, level * 6)

        company = CompetitorCompany.objects.create(
            name=name,
            specialization=rng.choice(specs),
            balance=balance.quantize(Decimal("0.01")),
            reputation=reputation,
            level=level,
            completed_contracts=contracts,
        )
        created.append(company)

    return created


@transaction.atomic
def process_competitors_game_day(
    game_day: int,
    demand_multiplier: Decimal = Decimal("1.00"),
    rng: random.Random | None = None,
) -> dict:
    log, created = CompetitorDayLog.objects.get_or_create(game_day=game_day)
    if not created:
        return {
            "game_day": game_day,
            "already_processed": True,
            "processed_companies": log.processed_companies,
            "total_contracts_completed": log.total_contracts_completed,
        }

    rng = rng or random.Random(game_day)
    competitors = list(
        CompetitorCompany.objects.select_for_update().filter(is_active=True)
    )

    total_contracts = 0
    for npc in competitors:
        daily_expenses = (
            Decimal("350.00") * Decimal(npc.level)
            + Decimal(npc.reputation) * Decimal("8.50")
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        win_chance = min(0.85, 0.25 + (npc.reputation / 200.0) + (npc.level * 0.04))
        contracts_today = 0
        if rng.random() <= win_chance:
            contracts_today = 1 if npc.level < 4 else rng.choice([1, 1, 2])

        daily_income = Decimal("0.00")
        if contracts_today > 0:
            base_contract_value = (
                Decimal("1200.00")
                + Decimal(npc.level * 650)
                + Decimal(npc.reputation * 25)
            )
            variance = Decimal(str(round(rng.uniform(0.85, 1.25), 2)))
            daily_income = (
                base_contract_value
                * Decimal(contracts_today)
                * demand_multiplier
                * variance
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

            npc.completed_contracts += contracts_today
            total_contracts += contracts_today

            rep_gain = rng.randint(1, 2) * contracts_today
            npc.reputation = min(100, npc.reputation + rep_gain)
        else:
            if rng.random() < 0.25 and npc.reputation > 1:
                npc.reputation -= 1

        npc.balance = (npc.balance + daily_income - daily_expenses).quantize(
            Decimal("0.01")
        )

        expected_level = 1 + (npc.completed_contracts // 8)
        if expected_level > npc.level and npc.reputation >= npc.level * 12:
            npc.level = expected_level

        npc.save(
            update_fields=["balance", "reputation", "level", "completed_contracts"]
        )

    log.processed_companies = len(competitors)
    log.total_contracts_completed = total_contracts
    log.save(update_fields=["processed_companies", "total_contracts_completed"])

    return {
        "game_day": game_day,
        "already_processed": False,
        "processed_companies": len(competitors),
        "total_contracts_completed": total_contracts,
    }
