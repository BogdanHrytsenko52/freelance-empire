from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsAdminRole

from .models import CompetitorCompany
from .serializers import CompetitorCompanySerializer, CompetitorSeedResponseSerializer
from .services import seed_competitors


class CompetitorViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CompetitorCompany.objects.filter(is_active=True)
    serializer_class = CompetitorCompanySerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ["specialization", "level"]
    ordering_fields = ["balance", "reputation", "level", "completed_contracts"]

    @extend_schema(
        summary="Ініціалізувати 25 NPC-компаній (якщо ще не створені)",
        request=None,
        responses={
            status.HTTP_201_CREATED: CompetitorSeedResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(
                description="NPC-компанії вже згенеровані"
            ),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(
                description="Лише для адміністратора"
            ),
        },
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="seed",
        permission_classes=[permissions.IsAuthenticated, IsAdminRole],
    )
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
