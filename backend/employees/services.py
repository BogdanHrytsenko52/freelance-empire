from decimal import Decimal

from django.db import transaction
from rest_framework.exceptions import ValidationError

from companies.models import Company

from .models import (
    LEVEL_PRODUCTIVITY_MAP,
    Candidate,
    Employee,
    EmployeeAvailability,
    EmployeeSkill,
)


@transaction.atomic
def hire_candidate(*, company: Company, candidate_id: int) -> Employee:
    locked_company = Company.objects.select_for_update().get(pk=company.pk)

    try:
        candidate = Candidate.objects.select_for_update().get(pk=candidate_id)
    except Candidate.DoesNotExist as exc:
        raise ValidationError({"candidate_id": "Кандидата не знайдено."}) from exc

    if not candidate.is_available:
        raise ValidationError({"candidate_id": "Цей кандидат уже найнятий."})

    # Кошти при наймі не списуються, щоденну зарплату списує симуляція

    if locked_company.balance < candidate.expected_salary:
        raise ValidationError(
            "Недостатньо коштів на балансі компанії для найму цього працівника."
        )

    employee = Employee.objects.create(
        company=locked_company,
        name=candidate.name,
        specialization=candidate.specialization,
        level=candidate.level,
        salary=candidate.expected_salary,
        productivity=LEVEL_PRODUCTIVITY_MAP.get(candidate.level, Decimal("1.00")),
    )

    if candidate.skills:
        skills_to_create = [
            EmployeeSkill(
                employee=employee,
                skill_type=skill_type,
                value=value,
            )
            for skill_type, value in candidate.skills.items()
        ]
        EmployeeSkill.objects.bulk_create(skills_to_create)

    candidate.is_available = False
    candidate.save(update_fields=["is_available"])

    return employee


@transaction.atomic
def fire_employee(*, employee: Employee) -> None:
    locked_employee = Employee.objects.select_for_update().get(pk=employee.pk)

    if locked_employee.availability == EmployeeAvailability.BUSY:
        raise ValidationError(
            "Неможливо звільнити працівника, поки він призначений на завдання"
            "Спочатку зніміть його із завдання"
        )

    skills_dict = {
        skill.skill_type: skill.value for skill in locked_employee.skills.all()
    }

    existing_candidate = (
        Candidate.objects.select_for_update()
        .filter(
            name=locked_employee.name,
            specialization=locked_employee.specialization,
            is_available=False,
        )
        .first()
    )

    if existing_candidate is not None:
        existing_candidate.level = locked_employee.level
        existing_candidate.expected_salary = locked_employee.salary
        existing_candidate.skills = skills_dict
        existing_candidate.is_available = True
        existing_candidate.save(
            update_fields=["level", "expected_salary", "skills", "is_available"]
        )
    else:
        Candidate.objects.create(
            name=locked_employee.name,
            specialization=locked_employee.specialization,
            level=locked_employee.level,
            expected_salary=locked_employee.salary,
            skills=skills_dict,
            is_available=True,
        )

    locked_employee.delete()
