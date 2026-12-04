import random
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from competitors.models import CompetitorCompany, CompetitorSpecialization

from .models import MarketCondition, MarketSnapshot

CONDITION_MULTIPLIERS = {
    MarketCondition.RECESSION: (Decimal("0.70"), Decimal("0.88")),
    MarketCondition.STABLE: (Decimal("0.92"), Decimal("1.10")),
    MarketCondition.GROWTH: (Decimal("1.12"), Decimal("1.30")),
    MarketCondition.BOOM: (Decimal("1.31"), Decimal("1.55")),
}


@transaction.atomic
def update_market_for_day(
    game_day: int, rng: random.Random | None = None
) -> MarketSnapshot:
    existing = MarketSnapshot.objects.filter(game_day=game_day).first()
    if existing:
        return existing

    rng = rng or random.Random(game_day * 31)
    prev = MarketSnapshot.objects.order_by("-game_day").first()

    all_conditions = [
        MarketCondition.RECESSION,
        MarketCondition.STABLE,
        MarketCondition.GROWTH,
        MarketCondition.BOOM,
    ]
    if prev and prev.condition in all_conditions:
        idx = all_conditions.index(prev.condition)
        step = rng.choices([-1, 0, 1], weights=[0.25, 0.50, 0.25])[0]
        new_idx = max(0, min(len(all_conditions) - 1, idx + step))
        condition = all_conditions[new_idx]
    else:
        condition = MarketCondition.STABLE

    low, high = CONDITION_MULTIPLIERS[condition]
    demand_index = Decimal(str(round(rng.uniform(float(low), float(high)), 2)))

    category_demand = {}
    for spec_code, _ in CompetitorSpecialization.choices:
        cat_modifier = Decimal(str(round(rng.uniform(0.85, 1.25), 2)))
        cat_value = (demand_index * cat_modifier).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        category_demand[spec_code] = str(cat_value)

    return MarketSnapshot.objects.create(
        game_day=game_day,
        condition=condition,
        demand_index=demand_index,
        category_demand=category_demand,
    )


def calculate_competitiveness(
    reputation: int,
    level: int,
    company_specialization: str,
    contract_category: str,
    snapshot: MarketSnapshot | None = None,
) -> Decimal:
    rep_score = Decimal(reputation) * Decimal("0.50")
    level_score = Decimal(level) * Decimal("6.00")

    if company_specialization == contract_category:
        spec_bonus = Decimal("20.00")
    elif company_specialization == CompetitorSpecialization.FULL_STACK:
        spec_bonus = Decimal("10.00")
    else:
        spec_bonus = Decimal("0.00")

    demand_factor = Decimal("1.00")
    if snapshot and contract_category in snapshot.category_demand:
        demand_factor = Decimal(str(snapshot.category_demand[contract_category]))

    raw_score = (rep_score + level_score + spec_bonus) * demand_factor
    return raw_score.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def simulate_contract_competition(
    player_company,
    contract_category: str,
    game_day: int,
    contract_id: int | None = None,
) -> dict:
    snapshot = update_market_for_day(game_day)
    player_spec = getattr(
        player_company, "specialization", CompetitorSpecialization.FULL_STACK
    )

    player_score = calculate_competitiveness(
        reputation=player_company.reputation,
        level=player_company.level,
        company_specialization=player_spec,
        contract_category=contract_category,
        snapshot=snapshot,
    )

    rivals = CompetitorCompany.objects.filter(is_active=True)
    scored_rivals = []
    for npc in rivals:
        npc_score = calculate_competitiveness(
            reputation=npc.reputation,
            level=npc.level,
            company_specialization=npc.specialization,
            contract_category=contract_category,
            snapshot=snapshot,
        )
        scored_rivals.append((npc, npc_score))

    scored_rivals.sort(key=lambda item: item[1], reverse=True)
    top_rivals = scored_rivals[:5]
    best_rival_score = top_rivals[0][1] if top_rivals else Decimal("0.00")

    total_pool = player_score + sum(s for _, s in top_rivals)
    win_probability = (
        (player_score / total_pool * Decimal("100.00")).quantize(Decimal("0.01"))
        if total_pool > 0
        else Decimal("100.00")
    )

    return {
        "contract_id": contract_id,
        "game_day": game_day,
        "contract_category": contract_category,
        "market_condition": snapshot.condition,
        "category_demand": snapshot.category_demand.get(contract_category, "1.00"),
        "player_competitiveness": player_score,
        "best_rival_competitiveness": best_rival_score,
        "estimated_win_probability_percent": win_probability,
        "top_rivals": [
            {"id": npc.id, "name": npc.name, "score": score}
            for npc, score in top_rivals
        ],
    }
