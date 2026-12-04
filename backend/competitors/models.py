from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class CompetitorSpecialization(models.TextChoices):
    WEB_DEV = "web_dev", "Веб-розробка"
    MOBILE_DEV = "mobile_dev", "Мобільна розробка"
    DESIGN = "design", "UI/UX Дизайн"
    DATA_AI = "data_ai", "Data Science та AI"
    DEVOPS = "devops", "DevOps та Хмарні рішення"
    FULL_STACK = "fullstack", "Комплексна розробка"


class CompetitorCompany(models.Model):
    name = models.CharField(max_length=120, unique=True)
    specialization = models.CharField(
        max_length=32,
        choices=CompetitorSpecialization.choices,
        default=CompetitorSpecialization.FULL_STACK,
    )
    balance = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("50000.00"),
    )
    reputation = models.IntegerField(
        default=10,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    level = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    completed_contracts = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-reputation", "-balance"]

    def __str__(self):
        return f"{self.name} (Lvl {self.level}, Rep {self.reputation})"


class CompetitorDayLog(models.Model):
    game_day = models.PositiveIntegerField(unique=True)
    processed_companies = models.PositiveIntegerField(default=0)
    total_contracts_completed = models.PositiveIntegerField(default=0)
    processed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Competitors Day #{self.game_day}"
