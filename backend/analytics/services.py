from decimal import Decimal, ROUND_HALF_UP
from django.db.models import Avg, Sum
from competitors.models import CompetitorCompany
from banking.models import Loan, LoanStatus
from banking.services import calculate_credit_score


def build_company_analytics(company, forecast_days: int = 7, period_income: Decimal | None = None, period_expenses: Decimal | None = None) -> dict:
    income = period_income if period_income is not None else (
        Decimal(company.completed_contracts) * Decimal("2200.00")
    ).quantize(Decimal("0.01"))
    expenses = period_expenses if period_expenses is not None else (
        Decimal(company.level) * Decimal("950.00")
    ).quantize(Decimal("0.01"))

    net_profit = (income - expenses).quantize(Decimal("0.01"))
    profit_margin = (
        ((net_profit / income) * Decimal("100.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if income > Decimal("0.00")
        else Decimal("0.00")
    )

    active_loans = Loan.objects.filter(
        company=company,
        status__in=[LoanStatus.ACTIVE, LoanStatus.OVERDUE],
    )
    total_debt = sum((l.remaining_balance for l in active_loans), Decimal("0.00"))
    daily_debt_service = sum((l.daily_payment for l in active_loans), Decimal("0.00"))

    estimated_daily_revenue = (
        Decimal("600.00") + Decimal(company.level * 450) + Decimal(company.reputation * 18)
    ).quantize(Decimal("0.01"))
    estimated_daily_cost = (
        Decimal("300.00") * Decimal(company.level) + daily_debt_service
    ).quantize(Decimal("0.01"))
    projected_daily_profit = (estimated_daily_revenue - estimated_daily_cost).quantize(Decimal("0.01"))
    projected_period_profit = (projected_daily_profit * Decimal(forecast_days)).quantize(Decimal("0.01"))

    credit_score = calculate_credit_score(company)
    debt_to_balance_ratio = (
        (total_debt / company.balance).quantize(Decimal("0.01"))
        if company.balance > Decimal("0.00")
        else Decimal("99.99") if total_debt > Decimal("0.00") else Decimal("0.00")
    )

    if company.balance < Decimal("0.00") or debt_to_balance_ratio > Decimal("1.50"):
        stability_rating = "critical"
    elif debt_to_balance_ratio > Decimal("0.60") or credit_score < 50:
        stability_rating = "moderate"
    else:
        stability_rating = "stable"

    agg = CompetitorCompany.objects.filter(is_active=True).aggregate(
        avg_balance=Avg("balance"),
        avg_reputation=Avg("reputation"),
        avg_contracts=Avg("completed_contracts"),
    )
    avg_npc_balance = Decimal(str(agg["avg_balance"] or "0.00")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    avg_npc_reputation = round(float(agg["avg_reputation"] or 0.0), 1)
    avg_npc_contracts = round(float(agg["avg_contracts"] or 0.0), 1)

    higher_ranked_count = CompetitorCompany.objects.filter(
        is_active=True,
        reputation__gt=company.reputation,
    ).count()

    return {
        "financial_summary": {
            "current_balance": company.balance,
            "period_income": income,
            "period_expenses": expenses,
            "net_profit": net_profit,
            "profit_margin_percent": profit_margin,
            "total_debt": total_debt,
        },
        "forecast": {
            "forecast_days": forecast_days,
            "projected_daily_profit": projected_daily_profit,
            "projected_total_profit": projected_period_profit,
            "projected_end_balance": (company.balance + projected_period_profit).quantize(Decimal("0.01")),
        },
        "stability": {
            "rating": stability_rating,
            "credit_score": credit_score,
            "debt_to_balance_ratio": debt_to_balance_ratio,
        },
        "competitor_benchmark": {
            "market_rank_by_reputation": higher_ranked_count + 1,
            "player_balance": company.balance,
            "npc_avg_balance": avg_npc_balance,
            "player_reputation": company.reputation,
            "npc_avg_reputation": avg_npc_reputation,
            "player_completed_contracts": company.completed_contracts,
            "npc_avg_completed_contracts": avg_npc_contracts,
        },
    }