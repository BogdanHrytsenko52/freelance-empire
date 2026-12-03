from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema
from .models import CompetitorCompany
from .serializers import CompetitorCompanySerializer
from .services import seed_competitors


class CompetitorViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CompetitorCompany.objects.filter(is_active=True)
    serializer_class = CompetitorCompanySerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["specialization", "level"]
    ordering_fields = ["balance", "reputation", "level", "completed_contracts"]

    @extend_schema(summary="Ініціалізувати 25 NPC-компаній (якщо ще не створені)")
    @action(detail=False, methods=["post"], url_path="seed", permission_classes=[permissions.IsAdminUser])
    def seed(self, request):
        if CompetitorCompany.objects.exists():
            return Response(
                {"detail": "NPC-компанії вже згенеровані."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        created = seed_competitors(count=25)
        return Response(
            {"created_count": len(created)},
            status=status.HTTP_201_CREATED,
        )