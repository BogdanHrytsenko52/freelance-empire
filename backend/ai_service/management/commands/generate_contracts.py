from decimal import Decimal
from random import choice, randint

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F

from ai_service.contract_generator import (
    CATEGORIES,
    ContractTextGenerator,
    fallback_contract,
)
from ai_service.groq_client import GroqClient
from ai_service.models import GeneratedContractSlot
from contracts.models import Contract
from simulation.calendar import current_game_day, get_clock
from simulation.models import GameClock

DIFFICULTY_SETTINGS = {
    1: (8000, 12000, 5, 9),
    2: (16000, 24000, 7, 11),
    3: (30000, 45000, 9, 13),
    4: (50000, 75000, 11, 15),
    5: (85000, 130000, 13, 17),
}


DIFFICULTY_WEIGHTS = {
    1: 15,
    2: 12,
    3: 10,
    4: 8,
    5: 5,
}


def choose_difficulty(counts, target):
    total_weight = sum(DIFFICULTY_WEIGHTS.values())

    missing_levels = [level for level in DIFFICULTY_SETTINGS if counts[level] == 0]

    remaining_slots = target - sum(counts.values())

    if (
        target >= len(DIFFICULTY_SETTINGS)
        and missing_levels
        and remaining_slots <= len(missing_levels)
    ):
        candidates = missing_levels
    else:
        candidates = DIFFICULTY_SETTINGS

    return max(
        candidates,
        key=lambda level: (
            target * DIFFICULTY_WEIGHTS[level] / total_weight - counts[level]
        ),
    )


class Command(BaseCommand):
    help = "Top up available contracts; repeated daily slots are idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=None)
        parser.add_argument("--ai-count", type=int, default=3)

    def handle(self, *args, **options):
        cap = getattr(
            settings,
            "AI_AVAILABLE_CONTRACT_LIMIT",
            50,
        )

        target = options["count"]

        if target is None:
            target = cap

        ai_count = options["ai_count"]

        if target < 1 or target > cap:
            raise CommandError(f"--count must be between 1 and {cap}.")

        if ai_count < 0:
            raise CommandError("--ai-count cannot be negative.")

        clock = get_clock()
        day = current_game_day(clock)

        created = 0
        ai_used = 0

        available = Contract.objects.filter(
            status="available",
            company__isnull=True,
        )

        generator = ContractTextGenerator(GroqClient())

        for slot in range(target):
            if available.count() >= target:
                break

            key = f"market:{day}:{slot}"

            if GeneratedContractSlot.objects.filter(key=key).exists():
                continue

            counts = {
                level: available.filter(difficulty=level).count()
                for level in DIFFICULTY_SETTINGS
            }

            difficulty = choose_difficulty(
                counts,
                target,
            )

            category = choice(CATEGORIES)

            spec = "backend" if category in ("REST API", "Automation") else "frontend"

            min_budget, max_budget, min_days, max_days = DIFFICULTY_SETTINGS[difficulty]

            budget = Decimal(
                randint(
                    min_budget // 100,
                    max_budget // 100,
                )
                * 100
            )

            duration = randint(
                min_days,
                max_days,
            )

            tasks = [
                {
                    "title": f"Implement {category}",
                    "required_specialization": spec,
                    "work_total": str(3 * difficulty),
                },
                {
                    "title": "Quality assurance",
                    "required_specialization": "qa",
                    "work_total": str(difficulty),
                },
            ]

            if ai_used < ai_count:
                ai_used += 1

                text = generator.generate(
                    category=category,
                    parameters={
                        "budget": str(budget),
                        "difficulty": difficulty,
                        "duration_days": duration,
                        "tasks": tasks,
                    },
                )
            else:
                text = fallback_contract(category)

            with transaction.atomic():
                GameClock.objects.filter(pk=clock.pk).update(
                    last_processed_day=F("last_processed_day")
                )

                if GeneratedContractSlot.objects.filter(key=key).exists():
                    continue

                if available.count() >= target:
                    break

                contract = Contract(
                    title=text.title[:200],
                    description=text.description,
                    client_name=text.client_name[:120],
                    client_personality=text.npc_personality[:120],
                    client_bio=text.client_story,
                    requirements="\n".join(text.requirements),
                    budget=budget,
                    difficulty=difficulty,
                    deadline=duration,
                    duration_days=duration,
                    task_templates=tasks,
                )

                contract.full_clean()
                contract.save()

                GeneratedContractSlot.objects.create(
                    key=key,
                    contract=contract,
                )

                created += 1

        self.stdout.write(
            f"Created {created} contract(s); "
            f"available target: {target}; "
            f"AI generation calls: {ai_used}."
        )
