from decimal import Decimal
from typing import TypedDict

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from companies.models import Company
from contracts.models import ContractStatus
from employees.models import Employee, EmployeeAvailability, Specialization
from finances.models import Transaction, TransactionType
from notifications.models import Notification, NotificationType
from simulation.calendar import current_game_day, get_clock
from simulation.deadlines import deadline_result, penalty_for_overdue_days
from simulation.progression import company_level
from simulation.quality import AcceptanceStatus, accept_project

from .models import Assignment, Project, ProjectStatus, ProjectTask, TaskStatus

ACTIVE_PROJECT_STATUSES = (ProjectStatus.ACTIVE, ProjectStatus.REWORK)

ADJACENT_SPECIALIZATIONS: dict[str, set[str]] = {
    Specialization.FRONTEND: {Specialization.FULLSTACK},
    Specialization.BACKEND: {Specialization.FULLSTACK},
    Specialization.FULLSTACK: {Specialization.FRONTEND, Specialization.BACKEND},
}


def _is_specialization_compatible(employee_spec: str, required_spec: str) -> bool:
    if employee_spec == required_spec:
        return True
    return required_spec in ADJACENT_SPECIALIZATIONS.get(employee_spec, set())


@transaction.atomic
def assign_employee_to_task(
    *,
    company: Company,
    project_id: int,
    task_id: int,
    employee_id: int,
) -> Project:
    try:
        project = Project.objects.select_for_update().get(
            pk=project_id,
            company=company,
        )
    except Project.DoesNotExist as exc:
        raise NotFound("Проєкт не знайдено.") from exc

    if project.status not in ACTIVE_PROJECT_STATUSES:
        raise ValidationError(
            "Неможливо призначати працівників на завершений або провалений проєкт."
        )

    try:
        task = ProjectTask.objects.select_for_update().get(
            pk=task_id,
            project=project,
        )
    except ProjectTask.DoesNotExist as exc:
        raise NotFound("Завдання не знайдено в цьому проєкті.") from exc

    if task.status == TaskStatus.DONE:
        raise ValidationError(
            "Неможливо призначити працівника на вже виконане завдання."
        )

    try:
        employee = Employee.objects.select_for_update().get(
            pk=employee_id,
            company=company,
        )
    except Employee.DoesNotExist as exc:
        raise ValidationError(
            {"employee_id": "Працівника не знайдено у вашій компанії."}
        ) from exc

    if employee.availability == EmployeeAvailability.SICK:
        raise ValidationError("Неможливо призначити працівника, який зараз хворіє.")

    if not _is_specialization_compatible(
        employee.specialization, task.required_specialization
    ):
        raise ValidationError(
            "Спеціалізація працівника несумісна з вимогами цього завдання"
        )

    if employee.availability == EmployeeAvailability.BUSY:
        raise ValidationError(
            "Цей працівник уже зайнятий іншим завданням. Спочатку зніміть його."
        )

    if Assignment.objects.filter(task=task, employee=employee).exists():
        raise ValidationError("Цей працівник уже призначений на це завдання.")

    # =========================================================================
    # TODO / УЗГОДЖЕННЯ (перевірка спеціалізації — з Богданом):
    # У симуляції Богдана закладено коефіцієнт 0.65 для суміжної спеціалізації,
    # тому зараз НЕ блокуємо призначення іншої спеціалізації.
    # Якщо вирішимо зробити сувору перевірку (тільки точний збіг + fullstack
    # для frontend/backend), можна додати валідацію тут.
    # =========================================================================

    Assignment.objects.create(task=task, employee=employee)

    employee.availability = EmployeeAvailability.BUSY
    employee.save(update_fields=["availability"])

    # =========================================================================
    # TODO / УЗГОДЖЕННЯ (перехід статусу завдання todo -> in_progress — з Богданом):
    # В API_CONTRACT.md зафіксовано, що статуси todo -> in_progress -> done змінює
    # виключно симуляція Богдана, тому зараз task.status тут НЕ змінюємо.
    # Якщо Богдан скаже переводити статус одразу при призначенні — розкоментуй:
    # if task.status == TaskStatus.TODO:
    #     task.status = TaskStatus.IN_PROGRESS
    #     task.save(update_fields=["status"])
    # =========================================================================

    return project


@transaction.atomic
def unassign_employee_from_task(
    *,
    company: Company,
    project_id: int,
    task_id: int,
    employee_id: int,
) -> Project:
    try:
        project = Project.objects.select_for_update().get(
            pk=project_id,
            company=company,
        )
    except Project.DoesNotExist as exc:
        raise NotFound("Проєкт не знайдено.") from exc

    if project.status not in ACTIVE_PROJECT_STATUSES:
        raise ValidationError(
            "Неможливо змінювати призначення у завершеному або проваленому проєкті."
        )

    try:
        task = ProjectTask.objects.select_for_update().get(
            pk=task_id,
            project=project,
        )
    except ProjectTask.DoesNotExist as exc:
        raise NotFound("Завдання не знайдено в цьому проєкті.") from exc

    try:
        employee = Employee.objects.select_for_update().get(
            pk=employee_id,
            company=company,
        )
    except Employee.DoesNotExist as exc:
        raise ValidationError(
            {"employee_id": "Працівника не знайдено у вашій компанії."}
        ) from exc

    assignment = Assignment.objects.filter(task=task, employee=employee).first()
    if assignment is None:
        raise ValidationError("Цей працівник не призначений на вказане завдання.")

    assignment.delete()

    has_other_active_assignments = Assignment.objects.filter(
        employee=employee,
        task__project__status__in=ACTIVE_PROJECT_STATUSES,
    ).exists()

    if (
        not has_other_active_assignments
        and employee.availability == EmployeeAvailability.BUSY
    ):
        employee.availability = EmployeeAvailability.AVAILABLE
        employee.save(update_fields=["availability"])

    return project


class ProjectSubmissionResult(TypedDict):
    project: Project
    result: str
    quality: Decimal
    quality_bonus: Decimal
    penalty: Decimal
    payout: Decimal
    reputation_change: int
    is_overdue: bool
    new_level: int


REWORK_PROGRESS_FACTOR = Decimal("0.70")


def _rollback_tasks_for_rework(project: Project) -> Decimal:
    tasks = list(project.tasks.select_for_update().all())
    if not tasks:
        return Decimal("70.0000")

    total_work = Decimal("0")
    total_done = Decimal("0")

    for task in tasks:
        new_done = (task.work_total * REWORK_PROGRESS_FACTOR).quantize(
            Decimal("0.0001")
        )
        task.work_done = new_done

        for assignment in list(task.assignments.all()):
            employee = Employee.objects.select_for_update().get(
                pk=assignment.employee_id
            )
            has_other_active_tasks = (
                Assignment.objects.filter(
                    employee=employee,
                    task__project__status__in=ACTIVE_PROJECT_STATUSES,
                )
                .exclude(task=task)
                .exclude(task__status=TaskStatus.DONE)
                .exists()
            )
            if has_other_active_tasks:
                assignment.delete()
            elif employee.availability == EmployeeAvailability.AVAILABLE:
                employee.availability = EmployeeAvailability.BUSY
                employee.save(update_fields=["availability"])

        task.status = (
            TaskStatus.IN_PROGRESS
            if task.assignments.exists()
            else TaskStatus.TODO
        )
        task.save(update_fields=["work_done", "status"])
        total_work += task.work_total
        total_done += new_done

    if total_work <= Decimal("0"):
        return Decimal("0.0000")

    return ((total_done / total_work) * Decimal("100")).quantize(Decimal("0.0001"))


def _release_employees_for_completed_project(project: Project) -> None:
    assigned_employee_ids = list(
        Assignment.objects.filter(task__project=project)
        .values_list("employee_id", flat=True)
        .distinct()
    )
    if not assigned_employee_ids:
        return

    busy_employees = Employee.objects.select_for_update().filter(
        pk__in=assigned_employee_ids,
        availability=EmployeeAvailability.BUSY,
    )
    for employee in busy_employees:
        has_other_active_tasks = (
            Assignment.objects.filter(
                employee=employee,
                task__project__status__in=ACTIVE_PROJECT_STATUSES,
            )
            .exclude(task__status=TaskStatus.DONE)
            .exists()
        )
        if not has_other_active_tasks:
            employee.availability = EmployeeAvailability.AVAILABLE
            employee.save(update_fields=["availability"])


@transaction.atomic
def submit_project(*, company: Company, project_id: int) -> ProjectSubmissionResult:
    locked_company = Company.objects.select_for_update().get(pk=company.pk)
    try:
        locked_project = (
            Project.objects.select_for_update()
            .select_related("contract")
            .get(pk=project_id, company=locked_company)
        )
    except Project.DoesNotExist as exc:
        raise NotFound("Проєкт не знайдено.") from exc

    if locked_project.status not in ACTIVE_PROJECT_STATUSES:
        raise ValidationError(
            "Здати можна лише активний проєкт або проєкт на доопрацюванні."
        )

    if locked_project.progress < Decimal("100"):
        raise ValidationError("Проєкт ще не завершено (прогрес має бути 100%).")

    game_day = current_game_day(get_clock())
    dl = deadline_result(
        current_day=game_day,
        deadline_day=locked_project.deadline,
        completed_day=game_day,
    )
    is_overdue = dl.overdue_days > 0
    penalty = penalty_for_overdue_days(
        agreed_budget=locked_project.contract.budget,
        overdue_days=dl.overdue_days,
    )

    result = accept_project(
        is_complete=True,
        quality=Decimal(locked_project.quality),
        agreed_budget=locked_project.contract.budget,
        penalties=penalty,
    )

    locked_company.reputation = max(
        0, min(100, locked_company.reputation + result.reputation_change)
    )

    if result.status == AcceptanceStatus.REWORK:
        locked_project.status = ProjectStatus.REWORK
        locked_project.progress = _rollback_tasks_for_rework(locked_project)
        locked_project.save(update_fields=["status", "progress"])
        locked_company.save(update_fields=["reputation"])

        Notification.objects.create(
            company=locked_company,
            title="Проєкт відправлено на доопрацювання",
            text=(
                f"Замовник не прийняв проєкт «{locked_project.contract.title}» через низьку якість "
                f"({result.quality}). Зміна репутації: {result.reputation_change:+d}."
            ),
            type=NotificationType.PENALTY,
        )
        return {
            "project": locked_project,
            "result": result.status.value,
            "quality": result.quality,
            "quality_bonus": result.quality_bonus,
            "penalty": penalty,
            "payout": result.payment,
            "reputation_change": result.reputation_change,
            "is_overdue": is_overdue,
            "new_level": locked_company.level,
        }

    locked_project.status = ProjectStatus.COMPLETED
    locked_project.completed_at = timezone.now()
    locked_project.save(update_fields=["status", "completed_at"])

    _release_employees_for_completed_project(locked_project)

    locked_project.contract.status = ContractStatus.COMPLETED
    locked_project.contract.save(update_fields=["status"])

    locked_company.balance += result.payment
    locked_company.completed_contracts += 1

    Transaction.objects.create(
        company=locked_company,
        amount=result.payment,
        type=TransactionType.CONTRACT_PAYMENT,
        description=f"Оплата за контракт «{locked_project.contract.title}»",
        game_day=max(1, game_day),
        idempotency_key=f"project_payment:{locked_project.pk}",
    )

    total_earned = Transaction.objects.filter(
        company=locked_company, amount__gt=0
    ).aggregate(total=Sum("amount")).get("total") or Decimal("0")
    level_rule = company_level(
        completed_contracts=locked_company.completed_contracts,
        reputation=locked_company.reputation,
        total_earned=total_earned,
        achieved_level=locked_company.level,
    )
    locked_company.level = level_rule.level
    locked_company.save(
        update_fields=["balance", "reputation", "completed_contracts", "level"]
    )

    Notification.objects.create(
        company=locked_company,
        title="Проєкт завершено",
        text=(
            f"Проєкт «{locked_project.contract.title}» здано. "
            f"Виплата: {result.payment} ₴, зміна репутації: {result.reputation_change:+d}."
        ),
        type=NotificationType.PROJECT_COMPLETED,
    )

    return {
        "project": locked_project,
        "result": result.status.value,
        "quality": result.quality,
        "quality_bonus": result.quality_bonus,
        "penalty": penalty,
        "payout": result.payment,
        "reputation_change": result.reputation_change,
        "is_overdue": is_overdue,
        "new_level": locked_company.level,
    }
