from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User, UserRole
from ai_service.chat import NpcContext, fallback_reply
from ai_service.models import Conversation
from ai_service.validators import NegotiationBounds
from banking.models import Loan
from companies.models import Company
from contracts.models import Contract
from contracts.services import accept_contract
from employees.models import Employee
from finances.models import Transaction
from projects.models import Project, ProjectStatus
from projects.services import assign_employee_to_task, submit_project
from simulation.adapters import EmpireGameDataAdapter
from simulation.calendar import get_clock
from simulation.engine import SimulationEngine
from simulation.models import WorkContribution

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.mark.parametrize(
    "forbidden",
    [{"role": "admin"}, {"is_staff": True}, {"is_superuser": True}],
)
def test_register_blocks_privilege_escalation(forbidden):
    api = APIClient()
    payload = {
        "username": "secuser",
        "email": "SecUser@Example.COM",
        "password": "StrongPassword987!",
        "password_confirm": "StrongPassword987!",
        **forbidden,
    }
    response = api.post("/api/auth/register/", payload, format="json")
    assert response.status_code == 400
    assert not User.objects.filter(username="secuser").exists()


def test_jwt_lifecycle_me_refresh_and_logout_blacklist():
    api = APIClient()
    password = "StrongPassword987!"
    reg = api.post(
        "/api/auth/register/",
        {
            "username": "jwtplayer",
            "email": "JWTPlayer@Example.COM",
            "password": password,
            "password_confirm": password,
        },
        format="json",
    )
    assert reg.status_code == 201, reg.data
    user = User.objects.get(username="jwtplayer")
    assert user.role == UserRole.PLAYER
    assert user.email == "jwtplayer@example.com"
    assert user.password != password and user.check_password(password)
    assert "password" not in reg.data

    assert api.get("/api/auth/me/").status_code == 401

    tokens = api.post(
        "/api/auth/token/",
        {"username": "jwtplayer", "password": password},
        format="json",
    )
    assert tokens.status_code == 200, tokens.data
    access = tokens.data["access"]
    refresh = tokens.data["refresh"]

    api.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me = api.get("/api/auth/me/")
    assert me.status_code == 200
    assert me.data["username"] == "jwtplayer"
    assert me.data["role"] == UserRole.PLAYER

    refreshed = api.post(
        "/api/auth/token/refresh/", {"refresh": refresh}, format="json"
    )
    assert refreshed.status_code == 200, refreshed.data
    new_refresh = refreshed.data.get("refresh", refresh)

    # Old rotated refresh token must no longer be accepted.
    if new_refresh != refresh:
        assert (
            api.post(
                "/api/auth/token/refresh/", {"refresh": refresh}, format="json"
            ).status_code
            == 401
        )

    logout = api.post("/api/auth/logout/", {"refresh": new_refresh}, format="json")
    assert logout.status_code == 205
    assert (
        api.post(
            "/api/auth/token/refresh/", {"refresh": new_refresh}, format="json"
        ).status_code
        == 401
    )


def test_rework_rolls_back_and_simulation_finishes_second_submission(company):
    now = timezone.now()
    clock = get_clock(now=now - timedelta(hours=3))
    Company.objects.filter(pk=company.pk).update(
        created_at=clock.started_at - timedelta(hours=1)
    )
    contract = Contract.objects.create(
        title="Rework API",
        client_name="Client",
        description="Build",
        budget=Decimal("10000.00"),
        difficulty=1,
        deadline=10,
        task_templates=[
            {
                "title": "Frontend",
                "required_specialization": "frontend",
                "work_total": "2",
            }
        ],
    )
    project = accept_contract(company=company, contract_id=contract.pk)
    Project.objects.filter(pk=project.pk).update(
        created_at=clock.started_at - timedelta(hours=1),
        progress=Decimal("100.0000"),
        quality=Decimal("50.0000"),
        deadline=20,
    )
    task = project.tasks.get()
    task.work_done = Decimal("2.0000")
    task.status = "done"
    task.save(update_fields=["work_done", "status"])

    rework_res = submit_project(company=company, project_id=project.pk)
    assert rework_res["result"] == "rework_required"
    project.refresh_from_db()
    task.refresh_from_db()
    company.refresh_from_db()
    assert project.status == ProjectStatus.REWORK
    assert project.progress == Decimal("70.0000")
    assert task.work_done == Decimal("1.4000")
    assert company.reputation == 45

    emp = Employee.objects.create(
        company=company,
        name="Senior FE",
        specialization="frontend",
        level="senior",
        salary=Decimal("3000.00"),
        productivity=Decimal("2.00"),
    )
    Employee.objects.filter(pk=emp.pk).update(
        hired_at=clock.started_at - timedelta(hours=1)
    )
    assign_employee_to_task(
        company=company, project_id=project.pk, task_id=task.pk, employee_id=emp.pk
    )
    project.tasks.get().assignments.update(
        assigned_at=clock.started_at - timedelta(hours=1)
    )

    # Simulation processes rework project and lifts quality from WorkContribution evidence.
    engine = SimulationEngine(EmpireGameDataAdapter())
    assert engine.process_pending_days(now=now).processed_days == 3

    project.refresh_from_db()
    assert project.progress == Decimal("100.0000")
    assert project.quality > Decimal("60.0000")
    assert WorkContribution.objects.filter(task=task).exists()

    final_res = submit_project(company=company, project_id=project.pk)
    assert final_res["result"] in ("accepted", "accepted_with_bonus")
    assert (
        Transaction.objects.filter(company=company, type="contract_payment").count()
        == 1
    )


def test_overdue_penalty_charged_only_once_at_submit(company):
    now = timezone.now()
    clock = get_clock(now=now - timedelta(hours=4))
    Company.objects.filter(pk=company.pk).update(
        created_at=clock.started_at - timedelta(hours=1)
    )
    contract = Contract.objects.create(
        title="Late Site",
        client_name="Client",
        description="Site",
        budget=Decimal("10000.00"),
        difficulty=1,
        deadline=1,
        task_templates=[
            {
                "title": "Frontend",
                "required_specialization": "frontend",
                "work_total": "1",
            }
        ],
    )
    project = accept_contract(company=company, contract_id=contract.pk)
    Project.objects.filter(pk=project.pk).update(
        created_at=clock.started_at - timedelta(hours=1),
        deadline=1,
    )
    emp = Employee.objects.create(
        company=company,
        name="Senior FE",
        specialization="frontend",
        level="senior",
        salary=Decimal("0.00"),
        productivity=Decimal("2.00"),
    )
    Employee.objects.filter(pk=emp.pk).update(
        hired_at=clock.started_at - timedelta(hours=1)
    )
    task = project.tasks.get()
    assign_employee_to_task(
        company=company, project_id=project.pk, task_id=task.pk, employee_id=emp.pk
    )
    task.assignments.update(assigned_at=clock.started_at - timedelta(hours=1))

    # Process 4 elapsed days (current game_day becomes 5, overdue by 4 days vs deadline=1).
    SimulationEngine(EmpireGameDataAdapter()).process_pending_days(now=now)
    assert not Transaction.objects.filter(company=company, type="penalty").exists()

    res = submit_project(company=company, project_id=project.pk)
    assert res["is_overdue"] is True
    # 4 overdue days * 2% = 8% of 10000 = 800.00
    assert res["penalty"] == Decimal("800.00")
    assert (
        Transaction.objects.filter(company=company, type="contract_payment").count()
        == 1
    )


def test_loan_disbursement_does_not_inflate_level_progression(company, auth_client):
    now = timezone.now()
    clock = get_clock(now=now - timedelta(hours=1))
    Company.objects.filter(pk=company.pk).update(
        created_at=clock.started_at - timedelta(hours=1),
        completed_contracts=5,
        reputation=50,
    )
    resp = auth_client.post(
        "/api/banking/loans/apply/",
        {"amount": "5000.00", "term_days": 5},
        format="json",
    )
    assert resp.status_code == 201, resp.data
    assert Loan.objects.filter(company=company).exists()

    SimulationEngine(EmpireGameDataAdapter()).process_pending_days(now=now)
    company.refresh_from_db()
    # Level 2 requires 30000 earned; loan_disbursement must not count toward total_earned.
    assert company.level == 1


def test_ai_fallback_quantizes_cent_budget_and_isolates_pending_accept(
    company, other_company, auth_client, other_auth_client
):
    bounds = NegotiationBounds(Decimal("80.008"), Decimal("120.013"), 3, 7)
    ctx = NpcContext("1", "Client", "Site", "friendly", "Req", bounds)
    reply = fallback_reply(ctx)
    assert reply.proposed_budget == reply.proposed_budget.quantize(Decimal("0.01"))

    contract = Contract.objects.create(
        title="Iso", client_name="C", description="D", budget=10000, deadline=5
    )
    Conversation.objects.create(
        contract=contract,
        company=company,
        proposed_budget=Decimal("11500.00"),
        proposed_deadline=7,
        pending_until=timezone.now() + timedelta(minutes=1),
    )
    # Company with pending reply cannot accept while reply is in flight.
    blocked = auth_client.post(f"/api/contracts/{contract.pk}/accept/")
    assert blocked.status_code == 400

    # Other company does not inherit company's proposed_budget.
    accepted = other_auth_client.post(f"/api/contracts/{contract.pk}/accept/")
    assert accepted.status_code == 201
    contract.refresh_from_db()
    assert contract.budget == Decimal("10000.00")
    assert contract.company_id == other_company.pk
