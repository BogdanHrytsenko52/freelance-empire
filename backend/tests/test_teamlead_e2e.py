from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APIClient

from companies.models import Company
from contracts.models import Contract
from employees.models import Candidate
from events.models import CompanyEvent, EventTemplate
from finances.models import Transaction
from projects.models import Project
from simulation.adapters import EmpireGameDataAdapter
from simulation.calendar import get_clock
from simulation.engine import SimulationEngine


@pytest.mark.django_db(transaction=True)
@override_settings(GROQ_ENABLED=False)
def test_full_gameplay_without_network_or_domain_mocks():
    api = APIClient()
    password = "EndToEnd-Example-8271!"
    response = api.post(
        "/api/auth/register/",
        {
            "username": "journey",
            "email": "journey@example.com",
            "password": password,
            "password_confirm": password,
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    response = api.post(
        "/api/auth/token/", {"username": "journey", "password": password}
    )
    assert response.status_code == 200, response.data
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    assert api.post("/api/companies/", {"name": "Journey Studio"}).status_code == 201
    company = Company.objects.get(name="Journey Studio")
    clock = get_clock()
    call_command("generate_contracts", count=1)
    call_command("seed_event_templates")
    contract = Contract.objects.get()
    employees = {}
    for spec in ("frontend", "qa"):
        candidate = Candidate.objects.create(
            name=f"Senior {spec}",
            specialization=spec,
            level="senior",
            expected_salary=3000,
            skills={"coding": 90},
        )
        assert api.get("/api/employees/candidates/").status_code == 200
        response = api.post("/api/employees/hire/", {"candidate_id": candidate.pk})
        assert response.status_code == 201, response.data
        employees[spec] = response.data["id"]
    company.refresh_from_db()
    assert company.balance == 100000  # No upfront monthly salary.
    chat = api.post(f"/api/contracts/{contract.pk}/chat/", {"text": "Discuss scope"})
    assert chat.status_code == 200 and chat.data["fallback"]
    accepted = api.post(f"/api/contracts/{contract.pk}/accept/")
    assert accepted.status_code == 201, accepted.data
    project = Project.objects.get(pk=accepted.data["id"])
    for task in project.tasks.all():
        response = api.post(
            f"/api/projects/{project.pk}/assign/",
            {
                "task_id": task.pk,
                "employee_id": employees[task.required_specialization],
            },
        )
        assert response.status_code == 200, response.data
    loan_response = api.post(
        "/api/banking/loans/apply/", {"amount": "5000.00", "term_days": 5}
    )
    assert loan_response.status_code == 201, loan_response.data
    assert Transaction.objects.filter(type="loan_disbursement", amount=5000).exists()
    engine = SimulationEngine(EmpireGameDataAdapter())
    now = clock.started_at + timedelta(hours=3)
    assert engine.process_pending_days(now=now).processed_days == 3
    project.refresh_from_db()
    assert project.progress == 100
    assert project.tasks.filter(status="done").count() == 2
    assert Transaction.objects.filter(type="salary").count() == 6
    assert Transaction.objects.filter(type="loan_repayment").exists()
    assert Transaction.objects.filter(type="loan_interest").exists()
    submitted = api.post(f"/api/projects/{project.pk}/submit/")
    assert submitted.status_code == 200, submitted.data
    project.refresh_from_db()
    assert project.status == "completed"
    assert Transaction.objects.filter(type="contract_payment").count() == 1
    template = EventTemplate.objects.get(code="unexpected_reward")
    event = CompanyEvent.objects.create(
        company=company, template=template, started_day=1, expires_day=10
    )
    chosen = api.post(
        f"/api/events/{event.pk}/choose/",
        {"choice_id": template.choices.get(code="accept").pk},
    )
    assert chosen.status_code == 200, chosen.data
    company.refresh_from_db()
    before = company.balance
    count = Transaction.objects.count()
    assert engine.process_pending_days(now=now).processed_days == 0
    company.refresh_from_db()
    assert company.balance == before
    assert Transaction.objects.count() == count
    assert api.get("/api/transactions/").status_code == 200
    assert company.balance == Decimal("100000") + sum(
        Transaction.objects.filter(company=company).values_list("amount", flat=True)
    )
