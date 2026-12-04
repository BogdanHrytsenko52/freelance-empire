from rest_framework import serializers

from competitors.models import CompetitorSpecialization

from .models import MarketSnapshot


class MarketSnapshotSerializer(serializers.ModelSerializer):
    condition_display = serializers.CharField(
        source="get_condition_display", read_only=True
    )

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
    contract_category = serializers.ChoiceField(
        choices=CompetitorSpecialization.choices, required=False
    )

    def validate(self, attrs):
        if not attrs.get("contract_id") and not attrs.get("contract_category"):
            raise serializers.ValidationError(
                "Потрібно передати contract_id або contract_category."
            )
        return attrs


class CompetitionRivalSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()
    score = serializers.DecimalField(max_digits=14, decimal_places=2)


class CompetitionEvaluateResponseSerializer(serializers.Serializer):
    contract_id = serializers.IntegerField(allow_null=True)
    game_day = serializers.IntegerField()
    contract_category = serializers.ChoiceField(
        choices=CompetitorSpecialization.choices
    )
    market_condition = serializers.CharField()
    category_demand = serializers.CharField()
    player_competitiveness = serializers.DecimalField(max_digits=14, decimal_places=2)
    best_rival_competitiveness = serializers.DecimalField(
        max_digits=14, decimal_places=2
    )
    estimated_win_probability_percent = serializers.DecimalField(
        max_digits=14, decimal_places=2
    )
    top_rivals = CompetitionRivalSerializer(many=True)
