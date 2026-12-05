from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from companies.models import Company
from employees.models import Specialization
from projects.models import Project, ProjectStatus, ProjectTask, TaskStatus
from simulation.calendar import current_game_day, get_clock
from simulation.progression import can_accept_contract

from .models import Contract, ContractStatus

DEFAULT_TASK_TEMPLATES: dict[int, list[dict[str, object]]] = {
    1: [
        {
            "title": "Верстка та інтерфейс",
            "required_specialization": Specialization.FRONTEND,
            "work_total": Decimal("60"),
        },
        {
            "title": "Тестування функціоналу",
            "required_specialization": Specialization.QA,
            "work_total": Decimal("30"),
        },
    ],
    2: [
        {
            "title": "Дизайн макетів",
            "required_specialization": Specialization.DESIGNER,
            "work_total": Decimal("50"),
        },
        {
            "title": "Реалізація клієнтської частини",
            "required_specialization": Specialization.FRONTEND,
            "work_total": Decimal("80"),
        },
        {
            "title": "Серверна логіка та API",
            "required_specialization": Specialization.BACKEND,
            "work_total": Decimal("80"),
        },
    ],
    3: [
        {
            "title": "UI/UX проєктування",
            "required_specialization": Specialization.DESIGNER,
            "work_total": Decimal("70"),
        },
        {
            "title": "Frontend-розробка",
            "required_specialization": Specialization.FRONTEND,
            "work_total": Decimal("110"),
        },
        {
            "title": "Backend та база даних",
            "required_specialization": Specialization.BACKEND,
            "work_total": Decimal("120"),
        },
        {
            "title": "QA та перевірка вимог",
            "required_specialization": Specialization.QA,
            "work_total": Decimal("60"),
        },
    ],
    4: [
        {
            "title": "Дизайн-система та прототипи",
            "required_specialization": Specialization.DESIGNER,
            "work_total": Decimal("90"),
        },
        {
            "title": "Складна клієнтська архітектура",
            "required_specialization": Specialization.FRONTEND,
            "work_total": Decimal("150"),
        },
        {
            "title": "Високонавантажений Backend",
            "required_specialization": Specialization.BACKEND,
            "work_total": Decimal("160"),
        },
        {
            "title": "Інтеграція модулів",
            "required_specialization": Specialization.FULLSTACK,
            "work_total": Decimal("110"),
        },
        {
            "title": "Навантажувальне та регресійне тестування",
            "required_specialization": Specialization.QA,
            "work_total": Decimal("80"),
        },
    ],
    5: [
        {
            "title": "Повний UX-аудит і дизайн",
            "required_specialization": Specialization.DESIGNER,
            "work_total": Decimal("120"),
        },
        {
            "title": "Enterprise Frontend",
            "required_specialization": Specialization.FRONTEND,
            "work_total": Decimal("200"),
        },
        {
            "title": "Enterprise Backend та безпека",
            "required_specialization": Specialization.BACKEND,
            "work_total": Decimal("220"),
        },
        {
            "title": "Наскрізна інтеграція (Fullstack)",
            "required_specialization": Specialization.FULLSTACK,
            "work_total": Decimal("150"),
        },
        {
            "title": "Повний цикл QA та приймальне тестування",
            "required_specialization": Specialization.QA,
            "work_total": Decimal("110"),
        },
    ],
}

MAX_TASK_WORK_TOTAL = Decimal("999999.9999")
TASK_WORK_QUANTUM = Decimal("0.0001")


def _build_tasks_for_project(project: Project, contract: Contract) -> list[ProjectTask]:
    valid_specializations = set(Specialization.values)
    raw_templates = (
        contract.task_templates if isinstance(contract.task_templates, list) else []
    )

    tasks: list[ProjectTask] = []
    for item in raw_templates:
        if not isinstance(item, dict):
            continue

        title = str(item.get("title", "")).strip()
        specialization = str(item.get("required_specialization", "")).lower().strip()
        raw_work_total = item.get("work_total")

        if (
            not title
            or specialization not in valid_specializations
            or isinstance(raw_work_total, bool)
        ):
            continue

        try:
            work_total = Decimal(str(raw_work_total))
        except (InvalidOperation, ValueError, TypeError):
            continue

        if not work_total.is_finite() or work_total <= Decimal("0"):
            continue

        if work_total > MAX_TASK_WORK_TOTAL:
            continue

        normalized = work_total.normalize()
        exponent = normalized.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -4:
            continue

        work_total = work_total.quantize(TASK_WORK_QUANTUM)

        tasks.append(
            ProjectTask(
                project=project,
                title=title[:200],
                required_specialization=specialization,
                work_total=work_total,
                work_done=Decimal("0"),
                status=TaskStatus.TODO,
            )
        )

    if not tasks:
        fallback_templates = DEFAULT_TASK_TEMPLATES.get(
            contract.difficulty,
            DEFAULT_TASK_TEMPLATES[1],
        )
        tasks = [
            ProjectTask(
                project=project,
                title=str(item["title"]),
                required_specialization=str(item["required_specialization"]),
                work_total=Decimal(str(item["work_total"])),
                work_done=Decimal("0"),
                status=TaskStatus.TODO,
            )
            for item in fallback_templates
        ]

    return tasks


@transaction.atomic
def accept_contract(*, company: Company, contract_id: int) -> Project:
    locked_company = Company.objects.select_for_update().get(pk=company.pk)

    try:
        contract = Contract.objects.select_for_update().get(pk=contract_id)
    except Contract.DoesNotExist as exc:
        raise NotFound("Контракт не знайдено.") from exc

    if contract.company_id is not None and contract.company_id != locked_company.pk:
        raise NotFound("Контракт не знайдено.")

    if contract.status not in {ContractStatus.AVAILABLE, ContractStatus.NEGOTIATING}:
        raise ValidationError("Цей контракт уже недоступний для прийняття.")

    if Project.objects.filter(contract=contract).exists():
        raise ValidationError("За цим контрактом уже створено проєкт.")

    active_projects_count = Project.objects.filter(
        company=locked_company,
        status__in=[ProjectStatus.ACTIVE, ProjectStatus.REWORK],
    ).count()
    required_level = max(1, min(5, contract.difficulty - 1))

    if locked_company.level < required_level:
        raise ValidationError("Рівень компанії занизький для цього контракту.")
    if not can_accept_contract(
        level=locked_company.level,
        active_projects=active_projects_count,
        required_level=required_level,
    ):
        raise ValidationError("Досягнуто ліміту активних проєктів.")

    game_day = current_game_day(get_clock())
    final_deadline_day = game_day + (contract.duration_days or contract.deadline)
    contract.duration_days = contract.duration_days or contract.deadline

    contract.company = locked_company
    contract.status = ContractStatus.ACCEPTED
    contract.accepted_at = timezone.now()
    contract.deadline = final_deadline_day
    contract.save(
        update_fields=["company", "status", "accepted_at", "deadline", "duration_days"]
    )

    project = Project.objects.create(
        company=locked_company,
        contract=contract,
        status=ProjectStatus.ACTIVE,
        progress=Decimal("0"),
        quality=Decimal("0"),
        deadline=final_deadline_day,
    )

    tasks = _build_tasks_for_project(project=project, contract=contract)
    ProjectTask.objects.bulk_create(tasks)

    return project
