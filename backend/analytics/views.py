from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from common.integrations import get_current_game_day, get_user_company

from .serializers import CompanyAnalyticsResponseSerializer
from .services import build_company_analytics


class CompanyAnalyticsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        responses=CompanyAnalyticsResponseSerializer,
        parameters=[
            OpenApiParameter(name="forecast_days", type=int, required=False, default=7),
        ],
    )
    def get(self, request):
        company = get_user_company(request.user)
        if not company:
            return Response(
                {"detail": "Компанію не знайдено."}, status=status.HTTP_404_NOT_FOUND
            )

        try:
            forecast_days = int(request.query_params.get("forecast_days", 7))
            if not (1 <= forecast_days <= 60):
                raise ValueError
        except ValueError:
            return Response(
                {"detail": "Параметр forecast_days має бути цілим числом від 1 до 60."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        current_day = get_current_game_day()
        game_day_from = max(1, current_day - forecast_days + 1)
        data = build_company_analytics(
            company=company,
            forecast_days=forecast_days,
            game_day_from=game_day_from,
        )
        return Response(data)
