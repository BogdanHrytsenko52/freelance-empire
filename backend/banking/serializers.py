from decimal import Decimal

from rest_framework import serializers

from .models import Loan, LoanPayment


class LoanPaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanPayment
        fields = [
            "id",
            "installment_number",
            "scheduled_game_day",
            "amount",
            "penalty_amount",
            "status",
            "paid_at",
        ]


class LoanSerializer(serializers.ModelSerializer):
    payments = LoanPaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id",
            "principal_amount",
            "interest_rate",
            "total_payable",
            "remaining_balance",
            "term_days",
            "daily_payment",
            "issued_game_day",
            "due_game_day",
            "overdue_days_count",
            "status",
            "payments",
        ]


class LoanRequestSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("1000.00")
    )
    term_days = serializers.IntegerField(min_value=3, max_value=30)


class LoanEligibilitySerializer(serializers.Serializer):
    credit_score = serializers.IntegerField(read_only=True)
    max_loan_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True
    )


class LoanRepaySerializer(serializers.Serializer):
    pass
