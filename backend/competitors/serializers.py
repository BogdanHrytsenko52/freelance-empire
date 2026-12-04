from rest_framework import serializers

from .models import CompetitorCompany


class CompetitorCompanySerializer(serializers.ModelSerializer):
    specialization_display = serializers.CharField(
        source="get_specialization_display", read_only=True
    )

    class Meta:
        model = CompetitorCompany
        fields = [
            "id",
            "name",
            "specialization",
            "specialization_display",
            "balance",
            "reputation",
            "level",
            "completed_contracts",
            "is_active",
        ]


class CompetitorSeedResponseSerializer(serializers.Serializer):
    created_count = serializers.IntegerField(read_only=True)
