from django.core.management.base import BaseCommand
from django.db import transaction

from events.models import EventChoice, EventEffect, EventTemplate
from simulation.event_templates import TEMPLATES

CHOICE_TEXT = {
    "accept": "Прийняти",
    "decline": "Відхилити",
    "support": "Підтримати",
    "ignore": "Проігнорувати",
    "donate": "Пожертвувати",
    "rest": "Дати відпочити",
    "reassign": "Перепризначити",
    "pressure": "Збільшити навантаження",
    "repair": "Полагодити",
    "workaround": "Застосувати обхідне рішення",
    "fix": "Виправити",
    "defer": "Відкласти",
    "recover": "Допомогти відновитися",
    "attend": "Відвідати",
    "skip": "Пропустити",
    "fund": "Профінансувати",
}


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
            if template.title != spec.title or template.description != spec.title:
                template.title = spec.title
                template.description = spec.title
                template.save(update_fields=["title", "description"])
            for item in spec.choices:
                choice, created = EventChoice.objects.get_or_create(
                    template=template,
                    code=item.code,
                    defaults={"text": CHOICE_TEXT.get(item.code, item.code)},
                )
                text = CHOICE_TEXT.get(item.code, item.code)
                if choice.text != text:
                    choice.text = text
                    choice.save(update_fields=["text"])
                if created:
                    EventEffect.objects.bulk_create(
                        [
                            EventEffect(choice=choice, effect_type=kind, value=value)
                            for kind, value in item.effects
                        ]
                    )
        self.stdout.write("Seeded 10 event templates (existing choices preserved).")
