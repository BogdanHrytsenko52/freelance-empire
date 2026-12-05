from datetime import timedelta
from decimal import Decimal
from random import Random

import pytest
from django.core.management import call_command
from django.utils import timezone

from contracts.models import Contract
from employees.models import Employee
from events.models import CompanyEvent, EventChoice, EventEffect, EventTemplate
from finances.models import Transaction
from projects.models import Assignment, Project, ProjectTask
from simulation.adapters import EmpireGameDataAdapter
from simulation.calendar import get_clock
from simulation.engine import SimulationEngine
from simulation.models import WorkContribution
from simulation.productivity import WorkerInput, allocate_work, daily_work

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(company):
    now = timezone.now()
    clock = get_clock(now=now)
    contract = Contract.objects.create(
        title="API",
        client_name="Client",
        description="API",
        budget=10000,
        deadline=5,
        company=company,
        status="accepted",
    )
    project = Project.objects.create(company=company, contract=contract, deadline=5)
    task = ProjectTask.objects.create(
        project=project, title="Build", required_specialization="backend", work_total=2
    )
    employee = Employee.objects.create(
        company=company,
        name="Dev",
        specialization="backend",
        level="middle",
        salary=3000,
        productivity=1,
        availability="busy",
    )
    Assignment.objects.create(task=task, employee=employee)
    return clock, project, task, employee


@pytest.mark.parametrize(
    "specialization,expected",
    [("backend", "1.0000"), ("fullstack", "0.6500"), ("designer", "0.0000")],
)
def test_player_progress_and_salary(company, world, specialization, expected):
    clock, project, task, employee = world
    employee.specialization = specialization
    employee.save()
    engine = SimulationEngine(EmpireGameDataAdapter())
    now = clock.started_at + timedelta(hours=1)
    assert engine.process_pending_days(now=now).processed_days == 1
    task.refresh_from_db()
    assert task.work_done == Decimal(expected)
    company.refresh_from_db()
    assert company.balance == Decimal("99900")
    assert Transaction.objects.filter(type="salary").count() == 1
    assert engine.process_pending_days(now=now).processed_days == 0


def test_completion_retains_quality_and_releases_worker(world):
    clock, project, task, employee = world
    SimulationEngine(EmpireGameDataAdapter()).process_pending_days(
        now=clock.started_at + timedelta(hours=3)
    )
    task.refresh_from_db()
    employee.refresh_from_db()
    project.refresh_from_db()
    assert task.work_done == task.work_total
    assert task.status == "done"
    assert employee.availability == "available"
    assert project.progress == 100
    assert 0 < project.quality <= 100
    assert project.status == "active"
    quality = project.quality
    Assignment.objects.all().delete()
    SimulationEngine(EmpireGameDataAdapter()).process_pending_days(
        now=clock.started_at + timedelta(hours=4)
    )
    project.refresh_from_db()
    assert project.quality == quality
    assert WorkContribution.objects.count() == 2


def test_unassigned_and_historical_cutoffs(world, company):
    clock, project, task, employee = world
    Assignment.objects.all().delete()
    Employee.objects.filter(pk=employee.pk).update(
        hired_at=clock.started_at + timedelta(hours=2)
    )
    SimulationEngine(EmpireGameDataAdapter()).process_pending_days(
        now=clock.started_at + timedelta(hours=1)
    )
    task.refresh_from_db()
    assert task.work_done == 0
    assert not Transaction.objects.filter(type="salary").exists()


def test_sick_recovery(world):
    clock, project, task, employee = world
    employee.availability = "sick"
    employee.sick_until_day = 1
    employee.save()
    engine = SimulationEngine(EmpireGameDataAdapter())
    engine.process_pending_days(now=clock.started_at + timedelta(hours=1))
    task.refresh_from_db()
    assert task.work_done == 0
    engine.process_pending_days(now=clock.started_at + timedelta(hours=2))
    task.refresh_from_db()
    employee.refresh_from_db()
    assert task.work_done == 1
    assert employee.sick_until_day is None


def test_seed_idempotent_and_event_cap(company):
    call_command("seed_event_templates")
    counts = (
        EventTemplate.objects.count(),
        EventChoice.objects.count(),
        EventEffect.objects.count(),
    )
    call_command("seed_event_templates")
    assert counts == (
        EventTemplate.objects.count(),
        EventChoice.objects.count(),
        EventEffect.objects.count(),
    )
    assert counts[0] == 10
    for template in EventTemplate.objects.all()[:2]:
        CompanyEvent.objects.create(
            company=company, template=template, started_day=1, expires_day=5
        )
    adapter = EmpireGameDataAdapter(rng=Random(1))
    adapter.generate_company_event(company, 1)
    assert company.events.count() == 2


def test_seed_updates_event_text_without_changing_history_or_effects(company):
    call_command("seed_event_templates")
    template = EventTemplate.objects.get(code="client_referral")
    choice = template.choices.get(code="accept")
    template_id, choice_id = template.pk, choice.pk
    effects_before = list(choice.effects.values_list("effect_type", "value"))
    event = CompanyEvent.objects.create(
        company=company,
        template=template,
        event_key="history-seed-regression",
        started_day=1,
        expires_day=2,
        status="resolved",
        chosen_option=choice,
        applied_effects=[{"effect_type": "reputation", "value": "3"}],
    )
    event_id = event.pk
    template.title = "Client referral"
    template.description = "Client referral"
    template.save(update_fields=["title", "description"])
    choice.text = "Accept"
    choice.save(update_fields=["text"])
    call_command("seed_event_templates")
    template.refresh_from_db()
    choice.refresh_from_db()
    event.refresh_from_db()
    assert template.title == "Рекомендація від клієнта"
    assert choice.text == "Прийняти"
    assert (template.pk, choice.pk, event.pk) == (template_id, choice_id, event_id)
    assert event.template_id == template.pk
    assert event.chosen_option_id == choice.pk
    assert event.applied_effects == [{"effect_type": "reputation", "value": "3"}]
    assert list(choice.effects.values_list("effect_type", "value")) == effects_before
    counts = (
        EventTemplate.objects.count(),
        EventChoice.objects.count(),
        EventEffect.objects.count(),
    )
    call_command("seed_event_templates")
    assert counts == (
        EventTemplate.objects.count(),
        EventChoice.objects.count(),
        EventEffect.objects.count(),
    )


@pytest.mark.parametrize(
    "ids,priorities",
    [(["a", "a"], None), (["a", "b"], None), (["a"], {"a": Decimal("-1")})],
)
def test_invalid_allocations(ids, priorities):
    with pytest.raises(ValueError):
        allocate_work(
            WorkerInput("1", Decimal("1"), "middle", "exact"), ids, priorities
        )


def test_numeric_modifier_and_negative_productivity():
    assert daily_work(
        WorkerInput("1", Decimal("1"), "middle", "exact", Decimal("1.25"))
    ) == Decimal("1.2500")
    with pytest.raises(ValueError):
        daily_work(WorkerInput("1", Decimal("-1"), "middle", "exact"))
