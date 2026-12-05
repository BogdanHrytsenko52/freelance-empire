from rest_framework import serializers

from .models import Contract


class ContractClientSerializer(serializers.Serializer):
    name = serializers.CharField(source="client_name", read_only=True)
    personality = serializers.CharField(source="client_personality", read_only=True)
    bio = serializers.CharField(source="client_bio", read_only=True)


class ContractSerializer(serializers.ModelSerializer):
    client = ContractClientSerializer(source="*", read_only=True)

    class Meta:
        model = Contract
        fields = [
            "id",
            "client",
            "title",
            "description",
            "budget",
            "difficulty",
            "deadline",
            "duration_days",
            "requirements",
            "status",
            "negotiations_count",
            "created_at",
            "accepted_at",
        ]
        read_only_fields = fields
