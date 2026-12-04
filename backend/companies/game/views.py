from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView


class GameStateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        game_day = 1

        company = getattr(request.user, "company", None)
        if company is None:
            from companies.models import Company

            company = Company.objects.filter(owner=request.user).first()

        if company is not None:
            for attr in ("game_day", "current_day", "day"):
                if hasattr(company, attr) and getattr(company, attr) is not None:
                    game_day = int(getattr(company, attr))
                    break

        return Response({"game_day": game_day})
