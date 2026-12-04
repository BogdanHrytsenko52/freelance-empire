from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F

from ai_service.contract_generator import CATEGORIES, ContractTextGenerator
from ai_service.groq_client import GroqClient
from ai_service.models import GeneratedContractSlot
from contracts.models import Contract
from simulation.calendar import current_game_day, get_clock
from simulation.models import GameClock


class Command(BaseCommand):
    help = "Top up available contracts; repeated daily slots are idempotent."

    def add_arguments(self, parser):
        parser.add_argument("--count", type=int, default=10)

    def handle(self, *args, **options):
        target = options["count"]
        cap = getattr(settings, "AI_AVAILABLE_CONTRACT_LIMIT", 20)
        if target < 1 or target > cap:
            raise CommandError(f"--count must be between 1 and {cap}.")
        clock = get_clock()
        day = current_game_day(clock)
        created = 0
        for slot in range(target):
            if (
                Contract.objects.filter(
                    status="available", company__isnull=True
                ).count()
                >= target
            ):
                break
            key = f"market:{day}:{slot}"
            if GeneratedContractSlot.objects.filter(key=key).exists():
                continue
            difficulty = slot % 5 + 1
            category = CATEGORIES[slot % len(CATEGORIES)]
            spec = "backend" if category in ("REST API", "Automation") else "frontend"
            budget = Decimal(5000 * difficulty)
            duration = 5 + difficulty * 2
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
            text = ContractTextGenerator(GroqClient()).generate(
                category=category,
                parameters={
                    "budget": str(budget),
                    "difficulty": difficulty,
                    "duration_days": duration,
                    "tasks": tasks,
                },
            )
            with transaction.atomic():
                GameClock.objects.filter(pk=clock.pk).update(
                    last_processed_day=F("last_processed_day")
                )
                if GeneratedContractSlot.objects.filter(key=key).exists():
                    continue
                if (
                    Contract.objects.filter(
                        status="available", company__isnull=True
                    ).count()
                    >= target
                ):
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
                    task_templates=tasks,
                )
                contract.full_clean()
                contract.save()
                GeneratedContractSlot.objects.create(key=key, contract=contract)
                created += 1
        self.stdout.write(f"Created {created} contract(s); available target: {target}.")
