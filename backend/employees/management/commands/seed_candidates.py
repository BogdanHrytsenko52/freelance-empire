from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand

from employees.models import Candidate, EmployeeLevel, Specialization

INITIAL_CANDIDATES: list[dict[str, Any]] = [
    # --- Frontend ---
    {
        "name": "Олексій Коваленко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("18000.00"),
        "skills": {"html_css": 65, "javascript": 55, "react": 45},
    },
    {
        "name": "Тарас Гриценко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("21000.00"),
        "skills": {"html_css": 70, "javascript": 62, "vue": 52},
    },
    {
        "name": "Марина Шевченко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("40000.00"),
        "skills": {"html_css": 85, "javascript": 80, "react": 78, "typescript": 72},
    },
    {
        "name": "Вікторія Бойко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("44000.00"),
        "skills": {"html_css": 84, "javascript": 82, "nextjs": 76, "typescript": 78},
    },
    {
        "name": "Дмитро Бондаренко",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("72000.00"),
        "skills": {"html_css": 95, "javascript": 92, "react": 90, "typescript": 88},
    },
    {
        "name": "Сергій Литвин",
        "specialization": Specialization.FRONTEND,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("78000.00"),
        "skills": {"html_css": 92, "javascript": 94, "react": 93, "architecture": 86},
    },
    # --- Backend ---
    {
        "name": "Андрій Мельник",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("20000.00"),
        "skills": {"python": 60, "django": 50, "sql": 55},
    },
    {
        "name": "Роман Кузьменко",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("23000.00"),
        "skills": {"python": 64, "fastapi": 58, "sql": 60},
    },
    {
        "name": "Олена Ткаченко",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("45000.00"),
        "skills": {"python": 82, "django": 80, "sql": 78, "docker": 68},
    },
    {
        "name": "Ярослав Олійник",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("49000.00"),
        "skills": {"python": 84, "django": 79, "postgresql": 82, "redis": 74},
    },
    {
        "name": "Максим Савченко",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("80000.00"),
        "skills": {"python": 95, "django": 92, "sql": 90, "architecture": 88},
    },
    {
        "name": "Ігор Тимошенко",
        "specialization": Specialization.BACKEND,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("86000.00"),
        "skills": {"python": 94, "django": 90, "postgresql": 93, "microservices": 89},
    },
    # --- Fullstack ---
    {
        "name": "Іван Поліщук",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("22000.00"),
        "skills": {"python": 55, "javascript": 58, "react": 48, "sql": 50},
    },
    {
        "name": "Дарина Гончар",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("25000.00"),
        "skills": {"nodejs": 60, "javascript": 62, "react": 55, "sql": 52},
    },
    {
        "name": "Софія Кравченко",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("48000.00"),
        "skills": {"python": 78, "django": 75, "react": 76, "typescript": 70},
    },
    {
        "name": "Богдан Руденко",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("52000.00"),
        "skills": {"nodejs": 80, "typescript": 79, "react": 81, "docker": 70},
    },
    {
        "name": "Артур Лисенко",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("85000.00"),
        "skills": {"python": 90, "django": 88, "react": 89, "devops": 80},
    },
    {
        "name": "Євгеній Карпенко",
        "specialization": Specialization.FULLSTACK,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("90000.00"),
        "skills": {"python": 91, "typescript": 90, "react": 92, "architecture": 88},
    },
    # --- Designer ---
    {
        "name": "Анастасія Мороз",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("16000.00"),
        "skills": {"figma": 68, "ui_design": 60, "ux_research": 45},
    },
    {
        "name": "Аліна Ковальчук",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("19000.00"),
        "skills": {"figma": 72, "ui_design": 64, "prototyping": 58},
    },
    {
        "name": "Катерина Павленко",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("36000.00"),
        "skills": {"figma": 86, "ui_design": 82, "ux_research": 75, "prototyping": 78},
    },
    {
        "name": "Валерія Демченко",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("41000.00"),
        "skills": {"figma": 88, "ui_design": 85, "motion_design": 76, "branding": 74},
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
    {
        "name": "Діана Соколова",
        "specialization": Specialization.DESIGNER,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("71000.00"),
        "skills": {
            "figma": 96,
            "ui_design": 93,
            "ux_research": 92,
            "product_design": 91,
        },
    },
    # --- QA ---
    {
        "name": "Юлія Захарченко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("15000.00"),
        "skills": {"manual_testing": 65, "bug_tracking": 60, "sql": 40},
    },
    {
        "name": "Денис Климчук",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.JUNIOR,
        "expected_salary": Decimal("18000.00"),
        "skills": {"manual_testing": 70, "api_testing": 58, "bug_tracking": 65},
    },
    {
        "name": "Борис Марченко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("35000.00"),
        "skills": {"manual_testing": 85, "automation": 72, "api_testing": 80},
    },
    {
        "name": "Ірина Василенко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.MIDDLE,
        "expected_salary": Decimal("39000.00"),
        "skills": {"manual_testing": 84, "automation": 79, "playwright": 76},
    },
    {
        "name": "Наталія Сидоренко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("65000.00"),
        "skills": {"manual_testing": 92, "automation": 90, "performance_testing": 85},
    },
    {
        "name": "Олександр Петренко",
        "specialization": Specialization.QA,
        "level": EmployeeLevel.SENIOR,
        "expected_salary": Decimal("70000.00"),
        "skills": {"manual_testing": 91, "automation": 94, "security_testing": 86},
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
