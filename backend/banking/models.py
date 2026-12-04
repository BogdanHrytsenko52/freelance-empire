from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class LoanStatus(models.TextChoices):
    ACTIVE = "active", "Активний"
    PAID_OFF = "paid_off", "Погашений"
    OVERDUE = "overdue", "Прострочений"
    DEFAULTED = "defaulted", "Дефолт"


class PaymentStatus(models.TextChoices):
    PENDING = "pending", "Очікує списання"
    PAID = "paid", "Сплачено"
    OVERDUE = "overdue", "Прострочено"


class Loan(models.Model):
    company = models.ForeignKey(
        getattr(settings, "GAME_COMPANY_MODEL", "companies.Company"),
        on_delete=models.CASCADE,
        related_name="loans",
    )
    principal_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("1000.00"))],
    )
    interest_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        help_text="Відсоткова ставка за весь строк кредиту (наприклад, 12.50%)",
    )
    total_payable = models.DecimalField(max_digits=14, decimal_places=2)
    remaining_balance = models.DecimalField(max_digits=14, decimal_places=2)
    term_days = models.PositiveIntegerField(validators=[MinValueValidator(3)])
    daily_payment = models.DecimalField(max_digits=14, decimal_places=2)
    issued_game_day = models.PositiveIntegerField()
    due_game_day = models.PositiveIntegerField()
    overdue_days_count = models.PositiveIntegerField(default=0)
    status = models.CharField(
        max_length=20,
        choices=LoanStatus.choices,
        default=LoanStatus.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Loan #{self.id} ({self.company}) — {self.remaining_balance} / {self.total_payable}"


class LoanPayment(models.Model):
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name="payments")
    installment_number = models.PositiveIntegerField()
    scheduled_game_day = models.PositiveIntegerField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    penalty_amount = models.DecimalField(
        max_digits=14, decimal_places=2, default=Decimal("0.00")
    )
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
    )
    idempotency_key = models.CharField(max_length=128, unique=True)
    processed_game_day = models.PositiveIntegerField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["installment_number"]
        unique_together = [("loan", "installment_number")]

    def __str__(self):
        return (
            f"Loan #{self.loan_id} Payment #{self.installment_number} ({self.status})"
        )
