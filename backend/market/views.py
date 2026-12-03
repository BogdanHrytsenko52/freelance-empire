from rest_framework import generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from common.integrations import get_user_company
from .models import MarketSnapshot
from .serializers import MarketSnapshotSerializer, CompetitionEvaluateSerializer
from .services import update_market_for_day, simulate_contract_competition


class CurrentMarketView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses=MarketSnapshotSerializer)
    def get(self, request):
        latest = MarketSnapshot.objects.order_by("-game_day").first()
        if latest is None:
            latest = update_market_for_day(game_day=1)
        return Response(MarketSnapshotSerializer(latest).data)


class MarketHistoryListView(generics.ListAPIView):
    queryset = MarketSnapshot.objects.all()
    serializer_class = MarketSnapshotSerializer
    permission_classes = [permissions.IsAuthenticated]


class MarketCompetitionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=CompetitionEvaluateSerializer)
    def post(self, request):
        serializer = CompetitionEvaluateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = get_user_company(request.user)
        if not company:
            return Response(
                {"detail": "У користувача ще немає створеної компанії."},
                status=status.HTTP_404_NOT_FOUND,
            )

        result = simulate_contract_competition(
            player_company=company,
            contract_category=serializer.validated_data["contract_category"],
            game_day=serializer.validated_data["game_day"],
        )
        return Response(result)