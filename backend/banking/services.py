from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from common.integrations import apply_company_balance_change, get_company_model

from .models import Loan, LoanPayment, LoanStatus, PaymentStatus

MIN_CREDIT_SCORE = 40
MAX_ACTIVE_LOANS = 2
LATE_PENALTY_RATE = Decimal("0.05")


def calculate_credit_score(company) -> int:
    score = 20
    score += min(30, int(company.reputation * 0.4))
    score += min(15, company.level * 3)
    score += min(15, company.completed_contracts // 2)

    if company.balance >= Decimal("100000.00"):
        score += 15
    elif company.balance >= Decimal("20000.00"):
        score += 8
    elif company.balance < Decimal("0.00"):
        score -= 25

    paid_loans = Loan.objects.filter(
        company=company, status=LoanStatus.PAID_OFF
    ).count()
    overdue_loans = Loan.objects.filter(
        company=company,
        status__in=[LoanStatus.OVERDUE, LoanStatus.DEFAULTED],
    ).count()

    score += min(10, paid_loans * 5)
    score -= overdue_loans * 25

    return max(0, min(100, score))


def calculate_max_loan_amount(company, credit_score: int | None = None) -> Decimal:
    score = (
        credit_score if credit_score is not None else calculate_credit_score(company)
    )
    if score < MIN_CREDIT_SCORE or company.balance < Decimal("0.00"):
        return Decimal("0.00")

    base_limit = (
        Decimal("15000.00")
        + Decimal(company.level * 12000)
        + Decimal(company.reputation * 500)
        + (max(Decimal("0.00"), company.balance) * Decimal("0.50"))
    )
    score_multiplier = Decimal(score) / Decimal("100")
    existing_debt = sum(
        (
            loan.remaining_balance
            for loan in Loan.objects.filter(
                company=company, status__in=[LoanStatus.ACTIVE, LoanStatus.OVERDUE]
            )
        ),
        Decimal("0.00"),
    )
    available = (base_limit * score_multiplier) - existing_debt
    return max(
        Decimal("0.00"), available.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )


def calculate_interest_rate(credit_score: int, term_days: int) -> Decimal:
    base_rate = Decimal("24.00") - (Decimal(credit_score) * Decimal("0.14"))
    term_surcharge = Decimal(term_days) * Decimal("0.25")
    rate = max(Decimal("5.00"), base_rate + term_surcharge)
    return rate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def check_loan_eligibility(
    company, requested_amount: Decimal, term_days: int
) -> tuple[bool, str, dict]:
    score = calculate_credit_score(company)
    max_amount = calculate_max_loan_amount(company, score)

    if company.balance < Decimal("0.00"):
        return (
            False,
            "Неможливо отримати кредит за наявності від'ємного балансу.",
            {"credit_score": score, "max_amount": max_amount},
        )

    if score < MIN_CREDIT_SCORE:
        return (
            False,
            f"Занизький кредитний рейтинг ({score} < {MIN_CREDIT_SCORE}).",
            {"credit_score": score, "max_amount": max_amount},
        )

    has_overdue = Loan.objects.filter(
        company=company,
        status__in=[LoanStatus.OVERDUE, LoanStatus.DEFAULTED],
    ).exists()
    if has_overdue:
        return (
            False,
            "У компанії є прострочені кредитні зобов'язання.",
            {"credit_score": score, "max_amount": max_amount},
        )

    active_count = Loan.objects.filter(
        company=company, status=LoanStatus.ACTIVE
    ).count()
    if active_count >= MAX_ACTIVE_LOANS:
        return (
            False,
            f"Досягнуто ліміт активних кредитів ({MAX_ACTIVE_LOANS}).",
            {"credit_score": score, "max_amount": max_amount},
        )

    if requested_amount > max_amount:
        return (
            False,
            f"Запитана сума перевищує доступний ліміт ({max_amount}).",
            {"credit_score": score, "max_amount": max_amount},
        )

    rate = calculate_interest_rate(score, term_days)
    return (
        True,
        "Кредит схвалено.",
        {
            "credit_score": score,
            "max_amount": max_amount,
            "interest_rate": rate,
        },
    )


@transaction.atomic
def issue_loan(company, amount: Decimal, term_days: int, current_game_day: int) -> Loan:
    company_model = get_company_model()
    company = company_model.objects.select_for_update().get(pk=company.pk)

    eligible, reason, meta = check_loan_eligibility(company, amount, term_days)
    if not eligible:
        raise ValueError(reason)

    rate = meta["interest_rate"]
    total_payable = (amount * (Decimal("1.00") + rate / Decimal("100.00"))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    daily_payment = (total_payable / Decimal(term_days)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    loan = Loan.objects.create(
        company=company,
        principal_amount=amount,
        interest_rate=rate,
        total_payable=total_payable,
        remaining_balance=total_payable,
        term_days=term_days,
        daily_payment=daily_payment,
        issued_game_day=current_game_day,
        due_game_day=current_game_day + term_days,
        status=LoanStatus.ACTIVE,
    )

    allocated = Decimal("0.00")
    payments = []
    for day_offset in range(1, term_days + 1):
        if day_offset < term_days:
            installment_amount = daily_payment
            allocated += installment_amount
        else:
            installment_amount = (total_payable - allocated).quantize(Decimal("0.01"))

        scheduled_day = current_game_day + day_offset
        payments.append(
            LoanPayment(
                loan=loan,
                installment_number=day_offset,
                scheduled_game_day=scheduled_day,
                amount=installment_amount,
                status=PaymentStatus.PENDING,
                idempotency_key=f"loan_{loan.id}_inst_{day_offset}",
            )
        )
    LoanPayment.objects.bulk_create(payments)

    apply_company_balance_change(
        company_id=company.id,
        amount=amount,
        reason=f"Отримання кредиту #{loan.id}",
        reference_key=f"loan_issue_{loan.id}",
    )

    return loan


@transaction.atomic
def process_loan_payments_for_day(game_day: int) -> dict:
    due_payments = (
        LoanPayment.objects.select_for_update()
        .select_related("loan", "loan__company")
        .filter(
            scheduled_game_day__lte=game_day,
            status__in=[PaymentStatus.PENDING, PaymentStatus.OVERDUE],
            loan__status__in=[LoanStatus.ACTIVE, LoanStatus.OVERDUE],
        )
        .order_by("loan_id", "installment_number")
    )

    paid_count = 0
    overdue_count = 0
    skipped_already_processed_today = 0

    for payment in due_payments:
        if (
            payment.processed_game_day == game_day
            or payment.status == PaymentStatus.PAID
        ):
            skipped_already_processed_today += 1
            continue

        loan = Loan.objects.select_for_update().get(pk=payment.loan_id)
        if loan.status in (LoanStatus.PAID_OFF, LoanStatus.DEFAULTED):
            continue

        company_model = get_company_model()
        company = company_model.objects.select_for_update().get(pk=loan.company_id)

        total_due = payment.amount + payment.penalty_amount
        if company.balance >= total_due:
            apply_company_balance_change(
                company_id=company.id,
                amount=-total_due,
                reason=f"Платіж #{payment.installment_number} за кредитом #{loan.id}",
                reference_key=payment.idempotency_key,
            )
            payment.status = PaymentStatus.PAID
            payment.processed_game_day = game_day
            payment.paid_at = timezone.now()
            payment.save(update_fields=["status", "processed_game_day", "paid_at"])

            loan.remaining_balance = max(
                Decimal("0.00"), loan.remaining_balance - payment.amount
            )
            if loan.remaining_balance == Decimal("0.00"):
                loan.status = LoanStatus.PAID_OFF
            elif not loan.payments.filter(status=PaymentStatus.OVERDUE).exists():
                loan.status = LoanStatus.ACTIVE
            loan.save(update_fields=["remaining_balance", "status"])
            paid_count += 1
        else:
            penalty = (payment.amount * LATE_PENALTY_RATE).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            payment.penalty_amount += penalty
            payment.status = PaymentStatus.OVERDUE
            payment.processed_game_day = game_day
            payment.save(
                update_fields=["penalty_amount", "status", "processed_game_day"]
            )

            already_counted_today = (
                loan.payments.filter(
                    status=PaymentStatus.OVERDUE,
                    processed_game_day=game_day,
                )
                .exclude(pk=payment.pk)
                .exists()
            )
            if not already_counted_today:
                loan.overdue_days_count += 1
            loan.status = (
                LoanStatus.DEFAULTED
                if loan.overdue_days_count >= 5
                else LoanStatus.OVERDUE
            )
            loan.save(update_fields=["overdue_days_count", "status"])
            overdue_count += 1

    return {
        "game_day": game_day,
        "paid_count": paid_count,
        "overdue_count": overdue_count,
        "skipped_count": skipped_already_processed_today,
    }


@transaction.atomic
def repay_loan_early(loan_id: int, company, current_game_day: int) -> Loan:
    loan = Loan.objects.select_for_update().get(pk=loan_id, company=company)
    if loan.status == LoanStatus.PAID_OFF:
        raise ValueError("Цей кредит уже повністю погашено.")

    unpaid_payments = list(
        loan.payments.select_for_update().filter(
            status__in=[PaymentStatus.PENDING, PaymentStatus.OVERDUE]
        )
    )
    penalties = sum((p.penalty_amount for p in unpaid_payments), Decimal("0.00"))
    total_to_pay = (loan.remaining_balance + penalties).quantize(Decimal("0.01"))

    apply_company_balance_change(
        company_id=company.id,
        amount=-total_to_pay,
        reason=f"Дострокове погашення кредиту #{loan.id}",
        reference_key=f"loan_early_repay_{loan.id}",
    )

    now = timezone.now()
    for p in unpaid_payments:
        p.status = PaymentStatus.PAID
        p.processed_game_day = current_game_day
        p.paid_at = now
    LoanPayment.objects.bulk_update(
        unpaid_payments, ["status", "processed_game_day", "paid_at"]
    )

    loan.remaining_balance = Decimal("0.00")
    loan.status = LoanStatus.PAID_OFF
    loan.save(update_fields=["remaining_balance", "status"])
    return loan
