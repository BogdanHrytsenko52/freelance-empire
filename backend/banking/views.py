from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from common.integrations import get_current_game_day, get_user_company

from .models import Loan
from .serializers import (
    LoanEligibilitySerializer,
    LoanRepaySerializer,
    LoanRequestSerializer,
    LoanSerializer,
)
from .services import (
    calculate_credit_score,
    calculate_max_loan_amount,
    issue_loan,
    repay_loan_early,
)

_LOAN_ID_PARAM = [OpenApiParameter("id", OpenApiTypes.INT, OpenApiParameter.PATH)]


@extend_schema_view(
    retrieve=extend_schema(parameters=_LOAN_ID_PARAM),
    repay=extend_schema(
        request=LoanRepaySerializer,
        responses=LoanSerializer,
        parameters=_LOAN_ID_PARAM,
    ),
)
class LoanViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LoanSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        company = get_user_company(self.request.user)
        if not company:
            return Loan.objects.none()
        return Loan.objects.filter(company=company).prefetch_related("payments")

    @extend_schema(
        summary="Кредитний рейтинг та максимальний ліміт компанії",
        responses=LoanEligibilitySerializer,
    )
    @action(detail=False, methods=["get"], url_path="eligibility")
    def eligibility(self, request):
        company = get_user_company(request.user)
        if not company:
            return Response(
                {"detail": "Компанію не знайдено."}, status=status.HTTP_404_NOT_FOUND
            )
        score = calculate_credit_score(company)
        max_amount = calculate_max_loan_amount(company, score)
        return Response(
            {
                "credit_score": score,
                "max_loan_amount": max_amount,
            }
        )

    @extend_schema(
        request=LoanRequestSerializer,
        responses={status.HTTP_201_CREATED: LoanSerializer},
    )
    @action(detail=False, methods=["post"], url_path="apply")
    def apply_loan(self, request):
        company = get_user_company(request.user)
        if not company:
            return Response(
                {"detail": "Компанію не знайдено."}, status=status.HTTP_404_NOT_FOUND
            )

        serializer = LoanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            loan = issue_loan(
                company=company,
                amount=serializer.validated_data["amount"],
                term_days=serializer.validated_data["term_days"],
                current_game_day=get_current_game_day(),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=LoanSerializer)
    @action(detail=True, methods=["post"], url_path="repay")
    def repay(self, request, pk=None):
        company = get_user_company(request.user)
        if not company:
            return Response(
                {"detail": "Компанію не знайдено."}, status=status.HTTP_404_NOT_FOUND
            )

        loan = self.get_object()
        serializer = LoanRepaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            updated_loan = repay_loan_early(
                loan_id=loan.id,
                company=company,
                current_game_day=get_current_game_day(),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(LoanSerializer(updated_loan).data)
