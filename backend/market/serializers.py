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
    contract_id = serializers.IntegerField(min_value=1, required=False)
    contract_category = serializers.ChoiceField(choices=CompetitorSpecialization.choices, required=False)

    def validate(self, attrs):
        if not attrs.get("contract_id") and not attrs.get("contract_category"):
            raise serializers.ValidationError("Потрібно передати contract_id або contract_category.")
        return attrs