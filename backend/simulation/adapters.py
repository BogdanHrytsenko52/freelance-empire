"""Player simulation over team-owned models, executed within the engine savepoint."""

from datetime import timedelta
from decimal import Decimal
from random import Random

from django.conf import settings
from django.db.models import Sum

from companies.models import Company
from events.models import CompanyEvent, EventTemplate
from finances.models import Transaction
from notifications.models import Notification

from .calendar import get_clock
from .economy import calculate_daily_salary_cost
from .event_templates import TEMPLATES
from .events_engine import ActiveEvent, generate_event
from .models import WorkContribution
from .productivity import WorkerInput, daily_work, specialization_match, work
from .progression import company_level
from .quality import QualityContribution, project_quality
from .repositories import ORMFinancialRepository
from .services import (
    FinancialOperation,
    FinancialService,
    SimulationIntegrationBlockedError,
)


class EmpireGameDataAdapter:
    def __init__(self, *, rng=None):
        self.rng = rng
        self.finances = FinancialService(ORMFinancialRepository())

    def process_day(self, *, game_day):
        from common.integrations import on_game_day_advanced

        clock = get_clock()
        end = clock.started_at + timedelta(
            seconds=game_day * settings.GAME_DAY_DURATION_SECONDS
        )
        companies = Company.objects.filter(created_at__lt=end).order_by("pk")
        count = 0
        for company in companies:
            self.process_company(company, game_day, end)
            count += 1
        on_game_day_advanced(game_day)
        return count

    def process_company(self, company, day, end):
        # A worker recovers on the day after their inclusive sick-until date.
        for employee in company.employees.filter(
            availability="sick", sick_until_day__lt=day
        ):
            active = (
                employee.assignments.filter(
                    task__project__status__in=["active", "rework"]
                )
                .exclude(task__status="done")
                .exists()
            )
            employee.availability = "busy" if active else "available"
            employee.sick_until_day = None
            employee.save(update_fields=["availability", "sick_until_day"])
        company.events.filter(status="pending", expires_day__lt=day).update(
            status="expired"
        )
        modifier = Decimal("1")
        for event in company.events.filter(
            status="resolved",
            started_day__lte=day,
            expires_day__gte=day,
            resolved_at__lt=end,
        ).prefetch_related("chosen_option__effects"):
            if event.chosen_option:
                for effect in event.chosen_option.effects.filter(
                    effect_type="productivity"
                ):
                    modifier *= effect.value

        used = set()
        for project in company.projects.filter(
            status__in=["active", "rework"], created_at__lt=end
        ):
            tasks = list(project.tasks.order_by("pk"))
            for task in tasks:
                if task.status == "done":
                    continue
                assignments = (
                    task.assignments.filter(
                        assigned_at__lt=end, employee__hired_at__lt=end
                    )
                    .select_related("employee")
                    .order_by("pk")
                )
                for assignment in assignments:
                    emp = assignment.employee
                    if emp.company_id != company.pk or emp.pk in used:
                        raise SimulationIntegrationBlockedError(
                            "Invalid concurrent worker assignment."
                        )
                    used.add(emp.pk)
                    match = specialization_match(
                        emp.specialization, task.required_specialization
                    )
                    capacity = daily_work(
                        WorkerInput(
                            str(emp.pk),
                            emp.productivity,
                            emp.level,
                            match,
                            modifier,
                            emp.availability != "sick",
                        )
                    )
                    added = min(
                        capacity, max(Decimal("0"), task.work_total - task.work_done)
                    )
                    if added:
                        task.work_done = work(task.work_done + added)
                        score = project_quality(
                            [
                                QualityContribution(
                                    added,
                                    emp.level,
                                    match,
                                    modifier,
                                    emp.specialization == "qa",
                                )
                            ]
                        )
                        WorkContribution.objects.create(
                            task=task,
                            employee=emp,
                            game_day=day,
                            work=added,
                            quality=score,
                        )
                if task.work_done >= task.work_total:
                    task.status = "done"
                elif task.work_done > 0:
                    task.status = "in_progress"
                task.save(update_fields=["work_done", "status"])
            total = sum((t.work_total for t in tasks), Decimal("0"))
            project.progress = (
                work(sum((t.work_done for t in tasks), Decimal("0")) * 100 / total)
                if total
                else Decimal("0")
            )
            evidence = list(WorkContribution.objects.filter(task__project=project))
            amount = sum((c.work for c in evidence), Decimal("0"))
            if amount:
                project.quality = work(
                    sum((c.work * c.quality for c in evidence), Decimal("0")) / amount
                )
            project.save(update_fields=["progress", "quality"])
            if day >= project.deadline - 1:
                overdue = day > project.deadline
                # Final submission owns monetary penalties, avoiding double charging.
                Notification.objects.get_or_create(
                    company=company,
                    type="penalty" if overdue else "deadline_soon",
                    title=f"Project #{project.pk}: {'overdue' if overdue else 'deadline soon'}",
                    defaults={"text": f"Deadline: game day {project.deadline}."},
                )

        for employee in company.employees.filter(availability="busy"):
            if (
                not employee.assignments.filter(
                    task__project__status__in=["active", "rework"]
                )
                .exclude(task__status="done")
                .exists()
            ):
                employee.availability = "available"
                employee.save(update_fields=["availability"])
        for employee in company.employees.filter(hired_at__lt=end):
            amount = calculate_daily_salary_cost([employee.salary])
            if amount:
                self.finances.apply(
                    FinancialOperation(
                        f"salary:{employee.pk}:{day}",
                        str(company.pk),
                        day,
                        "salary",
                        -amount,
                        f"Daily salary: employee #{employee.pk}",
                    )
                )
        # No unspecified operating expenses: default is explicitly zero.
        self.generate_company_event(company, day)
        earned = Transaction.objects.filter(
            company=company, type__in=["contract_payment", "event_reward"], amount__gt=0
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0")
        company.level = company_level(
            completed_contracts=company.completed_contracts,
            reputation=company.reputation,
            total_earned=earned,
            achieved_level=company.level,
        ).level
        company.save(update_fields=["level"])

    def generate_company_event(self, company, day):
        templates = {t.code: t for t in TEMPLATES}
        active = [
            ActiveEvent(
                e.event_key or str(e.pk), templates[e.template.code], e.started_day
            )
            for e in company.events.filter(status="pending").select_related("template")
            if e.template.code in templates
        ]
        if company.events.filter(status="pending").count() >= 2:
            return
        eligible = set(
            EventTemplate.objects.filter(is_active=True).values_list("code", flat=True)
        )
        if not company.employees.exists():
            eligible -= {"employee_illness", "burnout", "team_motivation", "training"}
        if not company.projects.filter(status__in=["active", "rework"]).exists():
            eligible -= {"critical_bug", "scope_change"}
        event = generate_event(
            company_id=str(company.pk),
            game_day=day,
            active_events=active,
            rng=self.rng or Random(f"company:{company.pk}:day:{day}"),
            eligible=eligible,
        )
        if event:
            row, created = CompanyEvent.objects.get_or_create(
                event_key=event.key,
                defaults={
                    "company": company,
                    "template": EventTemplate.objects.get(code=event.template.code),
                    "started_day": day,
                    "expires_day": event.expires_day,
                },
            )
            if created:
                Notification.objects.create(
                    company=company,
                    type="new_event",
                    title=event.template.title,
                    text=f"Event #{row.pk}: choose a response.",
                )
