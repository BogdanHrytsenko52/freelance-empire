from decimal import Decimal
from django.db import models
from competitors.models import CompetitorSpecialization


class MarketCondition(models.TextChoices):
    RECESSION = "recession", "Спад (Низький попит)"
    STABLE = "stable", "Стабільний ринок"
    GROWTH = "growth", "Зростання (Високий попит)"
    BOOM = "boom", "Технологічний бум"


class MarketSnapshot(models.Model):
    game_day = models.PositiveIntegerField(unique=True)
    condition = models.CharField(
        max_length=20,
        choices=MarketCondition.choices,
        default=MarketCondition.STABLE,
    )
    demand_index = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("1.00"),
        help_text="Загальний індекс попиту (наприклад, 0.70 - 1.50)",
    )
    category_demand = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-game_day"]

    def __str__(self):
        return f"Market Day #{self.game_day}: {self.condition} ({self.demand_index})"