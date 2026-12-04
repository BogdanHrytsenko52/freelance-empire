from rest_framework import serializers


class FinancialSummarySerializer(serializers.Serializer):
    current_balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    period_income = serializers.DecimalField(max_digits=14, decimal_places=2)
    period_expenses = serializers.DecimalField(max_digits=14, decimal_places=2)
    net_profit = serializers.DecimalField(max_digits=14, decimal_places=2)
    profit_margin_percent = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_debt = serializers.DecimalField(max_digits=14, decimal_places=2)


class ForecastSerializer(serializers.Serializer):
    forecast_days = serializers.IntegerField()
    projected_daily_profit = serializers.DecimalField(max_digits=14, decimal_places=2)
    projected_total_profit = serializers.DecimalField(max_digits=14, decimal_places=2)
    projected_end_balance = serializers.DecimalField(max_digits=14, decimal_places=2)


class StabilitySerializer(serializers.Serializer):
    rating = serializers.ChoiceField(choices=["critical", "moderate", "stable"])
    credit_score = serializers.IntegerField()
    debt_to_balance_ratio = serializers.DecimalField(max_digits=14, decimal_places=2)


class CompetitorBenchmarkSerializer(serializers.Serializer):
    market_rank_by_reputation = serializers.IntegerField()
    player_balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    npc_avg_balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    player_reputation = serializers.IntegerField()
    npc_avg_reputation = serializers.FloatField()
    player_completed_contracts = serializers.IntegerField()
    npc_avg_completed_contracts = serializers.FloatField()


class CompanyAnalyticsResponseSerializer(serializers.Serializer):
    financial_summary = FinancialSummarySerializer()
    forecast = ForecastSerializer()
    stability = StabilitySerializer()
    competitor_benchmark = CompetitorBenchmarkSerializer()
