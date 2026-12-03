from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from companies.models import Company

NPC_USERNAME_PREFIX = "npc_company_"

INITIAL_COMPANIES: list[dict[str, Any]] = [
    {
        "slug": "google",
        "name": "Google",
        "balance": Decimal("980000.00"),
        "reputation": 96,
        "level": 5,
        "completed_contracts": 54,
    },
    {
        "slug": "apple",
        "name": "Apple",
        "balance": Decimal("920000.00"),
        "reputation": 94,
        "level": 5,
        "completed_contracts": 49,
    },
    {
        "slug": "microsoft",
        "name": "Microsoft",
        "balance": Decimal("870000.00"),
        "reputation": 92,
        "level": 5,
        "completed_contracts": 46,
    },
    {
        "slug": "grammarly",
        "name": "Grammarly",
        "balance": Decimal("640000.00"),
        "reputation": 89,
        "level": 4,
        "completed_contracts": 38,
    },
    {
        "slug": "softserve",
        "name": "SoftServe",
        "balance": Decimal("560000.00"),
        "reputation": 86,
        "level": 4,
        "completed_contracts": 34,
    },
    {
        "slug": "epam",
        "name": "EPAM Systems",
        "balance": Decimal("520000.00"),
        "reputation": 84,
        "level": 4,
        "completed_contracts": 31,
    },
    {
        "slug": "ajax",
        "name": "Ajax Systems",
        "balance": Decimal("430000.00"),
        "reputation": 81,
        "level": 3,
        "completed_contracts": 26,
    },
    {
        "slug": "macpaw",
        "name": "MacPaw",
        "balance": Decimal("360000.00"),
        "reputation": 78,
        "level": 3,
        "completed_contracts": 22,
    },
    {
        "slug": "globallogic",
        "name": "GlobalLogic",
        "balance": Decimal("290000.00"),
        "reputation": 74,
        "level": 3,
        "completed_contracts": 18,
    },
]


class Command(BaseCommand):
    help = "Заповнює рейтинг 9 відомими NPC-компаніями без дублювання"

    def handle(self, *args, **options):
        user_model = get_user_model()
        created_count = 0

        for data in INITIAL_COMPANIES:
            username = f"{NPC_USERNAME_PREFIX}{data['slug']}"
            user, user_created = user_model.objects.get_or_create(
                username=username,
                defaults={
                    "email": f"{username}@npc.local",
                    "is_active": False,
                },
            )
            if user_created:
                user.set_unusable_password()
                user.save(update_fields=["password"])

            _, company_created = Company.objects.get_or_create(
                owner=user,
                defaults={
                    "name": data["name"],
                    "balance": data["balance"],
                    "reputation": data["reputation"],
                    "level": data["level"],
                    "completed_contracts": data["completed_contracts"],
                },
            )
            if company_created:
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed компаній завершено: створено {created_count}, "
                f"пропущено (вже існують) {len(INITIAL_COMPANIES) - created_count}."
            )
        )
