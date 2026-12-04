from django.core.management.base import BaseCommand
from django.db import transaction

from events.models import EventChoice, EventEffect, EventTemplate
from simulation.event_templates import TEMPLATES


class Command(BaseCommand):
    help = "Idempotently seed the ten server-owned event templates."

    @transaction.atomic
    def handle(self, *args, **options):
        for spec in TEMPLATES:
            template, _ = EventTemplate.objects.get_or_create(
                code=spec.code,
                defaults={
                    "title": spec.title,
                    "description": spec.title,
                    "kind": spec.category,
                    "duration_days": spec.duration_days,
                    "weight": spec.weight,
                },
            )
            for item in spec.choices:
                choice, created = EventChoice.objects.get_or_create(
                    template=template,
                    code=item.code,
                    defaults={"text": item.code.replace("_", " ").capitalize()},
                )
                if created:
                    EventEffect.objects.bulk_create(
                        [
                            EventEffect(choice=choice, effect_type=kind, value=value)
                            for kind, value in item.effects
                        ]
                    )
        self.stdout.write("Seeded 10 event templates (existing choices preserved).")
