from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand

from employees.models import Candidate, EmployeeLevel, Specialization

INITIAL_CANDIDATES: list[dict[str, Any]] = [
    # Frontend
    {
        "name": "Олексій Коваленко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("18000.00"),
        "skills": {"html_css": 65, "javascript": 55, "react": 45},
    },
    {
        "name": "Марина Шевченко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("40000.00"),
        "skills": {"html_css": 85, "javascript": 80, "react": 78, "typescript": 72},
    },
    {
        "name": "Дмитро Бондаренко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("72000.00"),
        "skills": {"html_css": 95, "javascript": 92, "react": 90, "typescript": 88},
    },
    # Backend
    {
        "name": "Андрій Мельник",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("20000.00"),
        "skills": {"python": 60, "django": 50, "sql": 55},
    },
    {
        "name": "Олена Ткаченко",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("45000.00"),
        "skills": {"python": 82, "django": 80, "sql": 78, "docker": 68},
    },
    {
        "name": "Максим Савченко",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("80000.00"),
        "skills": {"python": 95, "django": 92, "sql": 90, "architecture": 88},
    },
    # Fullstack
    {
        "name": "Іван Поліщук",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("22000.00"),
        "skills": {"python": 55, "javascript": 58, "react": 48, "sql": 50},
    },
    {
        "name": "Софія Кравченко",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("48000.00"),
        "skills": {"python": 78, "django": 75, "react": 76, "typescript": 70},
    },
    {
        "name": "Артур Лисенко",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("85000.00"),
        "skills": {"python": 90, "django": 88, "react": 89, "devops": 80},
    },
    # Designer
    {
        "name": "Анастасія Мороз",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("16000.00"),
        "skills": {"figma": 68, "ui_design": 60, "ux_research": 45},
    },
    {
        "name": "Катерина Павленко",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("36000.00"),
        "skills": {"figma": 86, "ui_design": 82, "ux_research": 75, "prototyping": 78},
    },
    {
        "name": "Владислав Романенко",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("66000.00"),
        "skills": {
            "figma": 95,
            "ui_design": 94,
            "ux_research": 88,
            "design_systems": 90,
        },
    },
    # QA
    {
        "name": "Юлія Захарченко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("15000.00"),
        "skills": {"manual_testing": 65, "bug_tracking": 60, "sql": 40},
    },
    {
        "name": "Борис Марченко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("35000.00"),
        "skills": {"manual_testing": 85, "automation": 72, "api_testing": 80},
    },
    {
        "name": "Наталія Сидоренко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("65000.00"),
        "skills": {"manual_testing": 92, "automation": 90, "performance_testing": 85},
    },
]


class Command(BaseCommand):
    help = "Заповнює базу початковим пулом кандидатів без дублювання."

    def handle(self, *args, **options):
        created_count = 0

        for data in INITIAL_CANDIDATES:
            _, created = Candidate.objects.get_or_create(
                name=data["name"],
                defaults={
                    "specialization": data["specialization"],
                    "level": data["level"],
                    "expected_salary": data["expected_salary"],
                    "skills": data["skills"],
                    "is_available": True,
                },
            )
            if created:
                created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed кандидатів завершено: створено {created_count}, "
                f"пропущено (вже існують) {len(INITIAL_CANDIDATES) - created_count}."
            )
        )
