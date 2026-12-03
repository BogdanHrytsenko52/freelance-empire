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
        from django.shortcuts import get_object_or_404
        from common.integrations import get_current_game_day
        from contracts.models import Contract

        serializer = CompetitionEvaluateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        company = get_user_company(request.user)
        if not company:
            return Response(
                {"detail": "У користувача ще немає створеної компанії."},
                status=status.HTTP_404_NOT_FOUND,
            )

        contract_id = serializer.validated_data.get("contract_id")
        category = serializer.validated_data.get("contract_category")
        if contract_id is not None:
            contract = get_object_or_404(Contract, pk=contract_id)
            if not category:
                category = getattr(contract, "category", None) or CompetitorSpecialization.FULL_STACK

        result = simulate_contract_competition(
            player_company=company,
            contract_category=category,
            game_day=get_current_game_day(),
            contract_id=contract_id,
        )
        return Response(result)