from decimal import Decimal
from typing import TypedDict

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from companies.models import Company
from employees.models import Employee, EmployeeAvailability
from finances.models import Transaction, TransactionType
from simulation.repositories import record_financial_transaction
from projects.models import Assignment, Project, ProjectStatus, TaskStatus
from simulation.calendar import current_game_day, get_clock

from .models import (
    CompanyEvent,
    EventChoice,
    EventEffect,
    EventEffectType,
    EventStatus,
)


class AppliedEffectSummary(TypedDict):
    effect_type: str
    value: str
    description: str


class EventChoiceResult(TypedDict):
    event: CompanyEvent
    effects: list[AppliedEffectSummary]


DEFAULT_SICK_DAYS = 2


def _apply_progress_to_tasks(
    *,
    project: Project,
    delta_percent: Decimal,
    single_task_only: bool,
) -> None:
    tasks = list(project.tasks.select_for_update().order_by("id"))
    if not tasks:
        return

    if single_task_only:
        if delta_percent >= Decimal("0"):
            target = next(
                (t for t in tasks if t.status != TaskStatus.DONE),
                tasks[0],
            )
        else:
            target = next(
                (t for t in tasks if t.work_done > Decimal("0")),
                tasks[0],
            )
        target_tasks = [target]
    else:
        target_tasks = tasks

    for task in target_tasks:
        work_delta = (task.work_total * delta_percent) / Decimal("100")
        new_done = (task.work_done + work_delta).quantize(Decimal("0.0001"))
        new_done = max(Decimal("0.0000"), min(task.work_total, new_done))
        task.work_done = new_done

        if new_done >= task.work_total and task.work_total > Decimal("0"):
            task.status = TaskStatus.DONE
        elif task.assignments.exists():
            task.status = TaskStatus.IN_PROGRESS
        else:
            task.status = TaskStatus.TODO

        task.save(update_fields=["work_done", "status"])

        if task.status == TaskStatus.DONE:
            assigned_ids = list(task.assignments.values_list("employee_id", flat=True))
            if assigned_ids:
                busy_employees = Employee.objects.select_for_update().filter(
                    pk__in=assigned_ids,
                    availability=EmployeeAvailability.BUSY,
                )
                for emp in busy_employees:
                    has_other_active_tasks = (
                        Assignment.objects.filter(
                            employee=emp,
                            task__project__status__in=[
                                ProjectStatus.ACTIVE,
                                ProjectStatus.REWORK,
                            ],
                        )
                        .exclude(task__status=TaskStatus.DONE)
                        .exists()
                    )
                    if not has_other_active_tasks:
                        emp.availability = EmployeeAvailability.AVAILABLE
                        emp.save(update_fields=["availability"])

    total_work = sum((t.work_total for t in tasks), Decimal("0"))
    total_done = sum((t.work_done for t in tasks), Decimal("0"))
    if total_work > Decimal("0"):
        project.progress = ((total_done / total_work) * Decimal("100")).quantize(
            Decimal("0.0001")
        )
        project.save(update_fields=["progress"])


def _apply_single_effect(
    *,
    company: Company,
    effect: EventEffect,
    event_id: int,
    event_title: str,
    game_day: int,
) -> AppliedEffectSummary:
    if effect.effect_type == EventEffectType.BALANCE:
        amount = effect.value
        if amount != Decimal("0.00"):
            tx_type = (
                TransactionType.EVENT_REWARD
                if amount > Decimal("0.00")
                else TransactionType.EVENT_COST
            )
            record_financial_transaction(
                company=company,
                amount=amount,
                type=tx_type,
                description=effect.description or f"Івент «{event_title}»",
                game_day=max(1, game_day),
                idempotency_key=f"event:{event_id}:effect:{effect.pk}",
            )
        return {
            "effect_type": effect.effect_type,
            "value": str(amount),
            "description": effect.description or f"Зміна балансу: {amount}",
        }

    if effect.effect_type == EventEffectType.REPUTATION:
        delta = int(effect.value)
        company.reputation = max(0, min(100, company.reputation + delta))
        return {
            "effect_type": effect.effect_type,
            "value": str(delta),
            "description": effect.description or f"Зміна репутації: {delta:+d}",
        }

    if effect.effect_type == EventEffectType.EMPLOYEE_SICK:
        count = max(1, int(abs(effect.value)))
        candidates = list(
            Employee.objects.select_for_update()
            .filter(company=company, availability=EmployeeAvailability.AVAILABLE)
            .order_by("?")[:count]
        )
        for emp in candidates:
            emp.availability = EmployeeAvailability.SICK
            emp.sick_until_day = game_day + DEFAULT_SICK_DAYS
            emp.save(update_fields=["availability", "sick_until_day"])
        return {
            "effect_type": effect.effect_type,
            "value": str(len(candidates)),
            "description": (
                effect.description
                or f"Працівників пішло на лікарняний: {len(candidates)}"
            ),
        }

    if effect.effect_type in {
        EventEffectType.PROJECT_PROGRESS,
        EventEffectType.TASK_PROGRESS,
    }:
        delta = Decimal(effect.value)
        active_project = (
            Project.objects.select_for_update()
            .filter(
                company=company,
                status__in=[ProjectStatus.ACTIVE, ProjectStatus.REWORK],
            )
            .first()
        )
        if active_project is not None:
            _apply_progress_to_tasks(
                project=active_project,
                delta_percent=delta,
                single_task_only=(effect.effect_type == EventEffectType.TASK_PROGRESS),
            )
        return {
            "effect_type": effect.effect_type,
            "value": str(delta),
            "description": (effect.description or f"Зміна прогресу проєкту: {delta:+}"),
        }

    if effect.effect_type == EventEffectType.PRODUCTIVITY:
        return {
            "effect_type": effect.effect_type,
            "value": str(effect.value),
            "description": (
                effect.description or f"Модифікатор продуктивності: x{effect.value}"
            ),
        }

    return {
        "effect_type": effect.effect_type,
        "value": str(effect.value),
        "description": effect.description,
    }


def choose_event_option(
    *,
    company: Company,
    event_id: int,
    choice_id: int,
) -> EventChoiceResult:
    try:
        event_snapshot = CompanyEvent.objects.get(pk=event_id, company=company)
    except CompanyEvent.DoesNotExist as exc:
        raise NotFound("Івент не знайдено.") from exc

    if event_snapshot.status != EventStatus.PENDING:
        raise ValidationError(
            "Рішення для цього івенту вже прийнято або його термін дії минув."
        )

    game_day = current_game_day(get_clock())
    if event_snapshot.expires_day and game_day > event_snapshot.expires_day:
        CompanyEvent.objects.filter(
            pk=event_snapshot.pk,
            status=EventStatus.PENDING,
        ).update(status=EventStatus.EXPIRED)
        raise ValidationError("Термін дії цього івенту вже минув.")

    with transaction.atomic():
        locked_company = Company.objects.select_for_update().get(pk=company.pk)

        try:
            event = (
                CompanyEvent.objects.select_for_update()
                .select_related("template")
                .get(pk=event_id, company=locked_company)
            )
        except CompanyEvent.DoesNotExist as exc:
            raise NotFound("Івент не знайдено.") from exc

        if event.status != EventStatus.PENDING:
            raise ValidationError(
                "Рішення для цього івенту вже прийнято або його термін дії минув."
            )

        game_day = current_game_day(get_clock())
        if event.expires_day and game_day > event.expires_day:
            raise ValidationError("Термін дії цього івенту вже минув.")

        try:
            choice = EventChoice.objects.prefetch_related("effects").get(
                pk=choice_id,
                template=event.template,
            )
        except EventChoice.DoesNotExist as exc:
            raise ValidationError(
                {"choice_id": "Цей варіант вибору не належить до вказаного івенту."}
            ) from exc

        applied_effects: list[AppliedEffectSummary] = []

        for effect in choice.effects.all():
            summary = _apply_single_effect(
                company=locked_company,
                effect=effect,
                event_id=event.pk,
                event_title=event.template.title,
                game_day=max(1, game_day),
            )
            applied_effects.append(summary)

        locked_company.save(update_fields=["balance", "reputation"])

        event.status = EventStatus.RESOLVED
        event.chosen_option = choice
        event.applied_effects = applied_effects
        event.resolved_at = timezone.now()
        event.save(
            update_fields=["status", "chosen_option", "applied_effects", "resolved_at"]
        )

        return {
            "event": event,
            "effects": applied_effects,
        }
