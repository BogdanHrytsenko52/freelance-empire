from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ContractStatus(models.TextChoices):
    AVAILABLE = "available", "Available"
    NEGOTIATING = "negotiating", "Negotiating"
    ACCEPTED = "accepted", "Accepted"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class ChatSender(models.TextChoices):
    PLAYER = "player", "Player"
    NPC = "npc", "NPC"


class Contract(models.Model):
    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="contracts",
    )

    client_name = models.CharField(max_length=120)
    client_personality = models.CharField(max_length=120, blank=True, default="")
    client_bio = models.TextField(blank=True, default="")

    title = models.CharField(max_length=200)
    description = models.TextField()
    budget = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    difficulty = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )

    deadline = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
    )
    duration_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
    )

    requirements = models.TextField(blank=True, default="")

    task_templates = models.JSONField(default=list, blank=True)

    status = models.CharField(
        max_length=20,
        choices=ContractStatus.choices,
        default=ContractStatus.AVAILABLE,
    )

    negotiations_count = models.PositiveSmallIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(difficulty__gte=1, difficulty__lte=5),
                name="contract_difficulty_range",
            ),
            models.CheckConstraint(
                condition=models.Q(deadline__gte=1),
                name="contract_deadline_min_1",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()}, {self.budget})"


class ChatMessage(models.Model):
    contract = models.ForeignKey(
        Contract,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.CharField(
        max_length=10,
        choices=ChatSender.choices,
    )
    content = models.TextField()
    is_fallback = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"[{self.sender}] Contract #{self.contract_id}: {self.content[:40]}"
