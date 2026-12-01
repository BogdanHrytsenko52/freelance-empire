from rest_framework import serializers
from competitors.models import CompetitorSpecialization
from .models import MarketSnapshot


class MarketSnapshotSerializer(serializers.ModelSerializer):
    condition_display = serializers.CharField(source="get_condition_display", read_only=True)

    class Meta:
        model = MarketSnapshot
        fields = [
            "id",
            "game_day",
            "condition",
            "condition_display",
            "demand_index",
            "category_demand",
            "created_at",
        ]


class CompetitionEvaluateSerializer(serializers.Serializer):
    contract_category = serializers.ChoiceField(choices=CompetitorSpecialization.choices)
    game_day = serializers.IntegerField(min_value=1, default=1)