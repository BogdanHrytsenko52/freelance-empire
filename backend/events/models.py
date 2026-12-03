from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models


class EventKind(models.TextChoices):
    POSITIVE = "positive", "Positive"
    NEGATIVE = "negative", "Negative"
    NEUTRAL = "neutral", "Neutral"


class EventStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RESOLVED = "resolved", "Resolved"
    EXPIRED = "expired", "Expired"


class EventEffectType(models.TextChoices):
    BALANCE = "balance", "Balance"
    REPUTATION = "reputation", "Reputation"
    PRODUCTIVITY = "productivity", "Productivity"
    TASK_PROGRESS = "task_progress", "Task Progress"
    EMPLOYEE_SICK = "employee_sick", "Employee Sick"
    PROJECT_PROGRESS = "project_progress", "Project Progress"


class EventTemplate(models.Model):
    code = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=200)
    description = models.TextField()
    kind = models.CharField(
        max_length=20,
        choices=EventKind.choices,
        default=EventKind.NEUTRAL,
    )
    duration_days = models.PositiveSmallIntegerField(
        default=2,
        validators=[MinValueValidator(1)],
    )
    weight = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.title} ({self.get_kind_display()})"


class EventChoice(models.Model):
    template = models.ForeignKey(
        EventTemplate,
        on_delete=models.CASCADE,
        related_name="choices",
    )
    code = models.CharField(max_length=64)
    text = models.CharField(max_length=255)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["template", "code"],
                name="unique_event_choice_code",
            ),
        ]

    def __str__(self) -> str:
        return f"[{self.template.title}] {self.text}"


class EventEffect(models.Model):
    choice = models.ForeignKey(
        EventChoice,
        on_delete=models.CASCADE,
        related_name="effects",
    )
    effect_type = models.CharField(
        max_length=30,
        choices=EventEffectType.choices,
    )
    value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    description = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.effect_type}: {self.value}"


class CompanyEvent(models.Model):
    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.CASCADE,
        related_name="events",
    )
    template = models.ForeignKey(
        EventTemplate,
        on_delete=models.CASCADE,
        related_name="company_events",
    )
    event_key = models.CharField(
        max_length=128,
        unique=True,
        null=True,
        blank=True,
    )
    started_day = models.PositiveIntegerField(default=0)
    expires_day = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=20,
        choices=EventStatus.choices,
        default=EventStatus.PENDING,
    )
    chosen_option = models.ForeignKey(
        EventChoice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="company_events",
    )
    applied_effects = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["company", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.company.name}: {self.template.title} ({self.status})"
