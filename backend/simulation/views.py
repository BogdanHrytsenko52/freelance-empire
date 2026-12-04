"""Authenticated projection of the authoritative global clock."""

from datetime import timedelta

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .calendar import current_game_day, get_clock


class GameStateSerializer(serializers.Serializer):
    game_day = serializers.IntegerField()
    last_processed_day = serializers.IntegerField()
    next_tick_at = serializers.DateTimeField()


class GameStateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=GameStateSerializer)
    def get(self, request):
        clock = get_clock()
        day = current_game_day(clock)
        return Response(
            GameStateSerializer(
                {
                    "game_day": day,
                    "last_processed_day": clock.last_processed_day,
                    "next_tick_at": clock.started_at
                    + timedelta(seconds=day * settings.GAME_DAY_DURATION_SECONDS),
                }
            ).data
        )
