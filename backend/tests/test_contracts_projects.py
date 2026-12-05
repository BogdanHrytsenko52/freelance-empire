from decimal import Decimal

import pytest
from rest_framework import status

from contracts.models import Contract, ContractStatus
from employees.models import (
    Employee,
    EmployeeAvailability,
    EmployeeLevel,
    Specialization,
)
from finances.models import Transaction, TransactionType
from notifications.models import Notification, NotificationType
from projects.models import (
    Assignment,
    Project,
    ProjectStatus,
    ProjectTask,
    TaskStatus,
)


def _extract_results(data):
    if isinstance(data, dict) and "results" in data:
        return data["results"]
    return data


def _make_contract(**overrides) -> Contract:
    defaults = {
        "client_name": "Test Client",
        "title": "Landing Page",
        "description": "Створити лендінг для продукту.",
        "budget": Decimal("25000.00"),
        "difficulty": 1,
        "deadline": 10,
        "status": ContractStatus.AVAILABLE,
    }
    defaults.update(overrides)
    return Contract.objects.create(**defaults)


# CONTRACTS


@pytest.mark.django_db
def test_list_contracts_shows_available_and_own_hides_other_company(
    auth_client,
    company,
    other_company,
):
    free_contract = _make_contract(title="Free Contract")
    own_contract = _make_contract(
        title="Own Contract",
        company=company,
        status=ContractStatus.ACCEPTED,
    )
    _make_contract(
        title="Rival Contract",
        company=other_company,
        status=ContractStatus.ACCEPTED,
    )

    response = auth_client.get("/api/contracts/")
    assert response.status_code == status.HTTP_200_OK
    ids = {item["id"] for item in _extract_results(response.data)}
    assert ids == {free_contract.id, own_contract.id}


@pytest.mark.django_db
def test_contract_detail_hides_other_company_contract(
    auth_client,
    company,
    other_company,
):
    rival_contract = _make_contract(
        title="Secret Rival Contract",
        company=other_company,
        status=ContractStatus.NEGOTIATING,
    )

    response = auth_client.get(f"/api/contracts/{rival_contract.id}/")
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_accept_contract_creates_project_and_default_tasks(auth_client, company):
    contract = _make_contract(title="Corporate Site", difficulty=1, deadline=7)

    response = auth_client.post(f"/api/contracts/{contract.id}/accept/")
    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["status"] == ProjectStatus.ACTIVE
    assert len(response.data["tasks"]) == 2

    contract.refresh_from_db()
    assert contract.status == ContractStatus.ACCEPTED
    assert contract.company_id == company.id
    assert contract.accepted_at is not None


@pytest.mark.django_db
def test_accept_contract_filters_invalid_decimal_templates_and_keeps_valid(
    auth_client,
    company,
):
    contract = _make_contract(
        title="AI Generated Tasks",
        task_templates=[
            {
                "title": "NaN Task",
                "required_specialization": Specialization.BACKEND,
                "work_total": "NaN",
            },
            {
                "title": "Infinity Task",
                "required_specialization": Specialization.BACKEND,
                "work_total": "Infinity",
            },
            {
                "title": "Overflow Task",
                "required_specialization": Specialization.BACKEND,
                "work_total": "1000000.0000",
            },
            {
                "title": "Too Precise Task",
                "required_specialization": Specialization.BACKEND,
                "work_total": "12.12345",
            },
            {
                "title": "Bool Task",
                "required_specialization": Specialization.BACKEND,
                "work_total": True,
            },
            {
                "title": "Valid Normalized Task",
                "required_specialization": Specialization.BACKEND,
                "work_total": "45.50000",
            },
        ],
    )

    response = auth_client.post(f"/api/contracts/{contract.id}/accept/")
    assert response.status_code == status.HTTP_201_CREATED

    tasks = list(ProjectTask.objects.filter(project_id=response.data["id"]))
    assert len(tasks) == 1
    assert tasks[0].title == "Valid Normalized Task"
    assert tasks[0].work_total == Decimal("45.5000")


@pytest.mark.django_db
def test_accept_contract_falls_back_to_defaults_when_all_templates_invalid(
    auth_client,
    company,
):
    company.level = 2
    company.save(update_fields=["level"])

    contract = _make_contract(
        title="Broken Templates",
        difficulty=2,
        task_templates=[
            {
                "title": "Bad 1",
                "required_specialization": Specialization.BACKEND,
                "work_total": "NaN",
            },
            {
                "title": "Bad 2",
                "required_specialization": "unknown_spec",
                "work_total": "50",
            },
        ],
    )

    response = auth_client.post(f"/api/contracts/{contract.id}/accept/")
    assert response.status_code == status.HTTP_201_CREATED
    assert ProjectTask.objects.filter(project_id=response.data["id"]).count() == 3


@pytest.mark.django_db
def test_accept_contract_fails_when_company_level_too_low(auth_client, company):
    contract = _make_contract(title="Enterprise Platform", difficulty=5)

    response = auth_client.post(f"/api/contracts/{contract.id}/accept/")
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    contract.refresh_from_db()
    assert contract.status == ContractStatus.AVAILABLE
    assert Project.objects.filter(contract=contract).count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("company_level", "difficulty", "expected_status"),
    [
        (1, 1, status.HTTP_201_CREATED),
        (1, 2, status.HTTP_201_CREATED),
        (1, 3, status.HTTP_400_BAD_REQUEST),
        (2, 3, status.HTTP_201_CREATED),
        (2, 4, status.HTTP_400_BAD_REQUEST),
        (3, 4, status.HTTP_201_CREATED),
        (3, 5, status.HTTP_400_BAD_REQUEST),
        (4, 5, status.HTTP_201_CREATED),
        (5, 5, status.HTTP_201_CREATED),
    ],
)
def test_contract_difficulty_gate_matches_company_level(
    auth_client, company, company_level, difficulty, expected_status
):
    company.level = company_level
    company.save(update_fields=["level"])
    contract = _make_contract(difficulty=difficulty)

    response = auth_client.post(f"/api/contracts/{contract.id}/accept/")

    assert response.status_code == expected_status


@pytest.mark.django_db
def test_contract_errors_distinguish_level_and_active_project_limit(
    auth_client, company
):
    company.level = 1
    company.save(update_fields=["level"])

    too_difficult = _make_contract(difficulty=3)
    level_error = auth_client.post(f"/api/contracts/{too_difficult.id}/accept/")

    assert level_error.status_code == status.HTTP_400_BAD_REQUEST

    level_message = (
        level_error.data["detail"]
        if isinstance(level_error.data, dict)
        else level_error.data[0]
    )
    assert level_message == "Рівень компанії занизький для цього контракту."

    for _ in range(2):
        allowed = _make_contract(difficulty=1)
        accepted = auth_client.post(f"/api/contracts/{allowed.id}/accept/")
        assert accepted.status_code == status.HTTP_201_CREATED

    limited = _make_contract(difficulty=1)
    limit_error = auth_client.post(f"/api/contracts/{limited.id}/accept/")

    assert limit_error.status_code == status.HTTP_400_BAD_REQUEST

    limit_message = (
        limit_error.data["detail"]
        if isinstance(limit_error.data, dict)
        else limit_error.data[0]
    )
    assert limit_message == "Досягнуто ліміту активних проєктів."

    assert (
        Project.objects.filter(company=company, status=ProjectStatus.ACTIVE).count()
        == 2
    )

    limited.refresh_from_db()
    assert limited.status == ContractStatus.AVAILABLE


@pytest.mark.django_db
def test_accept_already_accepted_contract_fails(
    auth_client,
    other_auth_client,
    company,
    other_company,
):
    contract = _make_contract(title="Hot Contract")

    first = auth_client.post(f"/api/contracts/{contract.id}/accept/")
    assert first.status_code == status.HTTP_201_CREATED

    second = other_auth_client.post(f"/api/contracts/{contract.id}/accept/")
    assert second.status_code in {
        status.HTTP_400_BAD_REQUEST,
        status.HTTP_404_NOT_FOUND,
    }


# PROJECTS: ASSIGN / UNASSIGN / SUBMIT / REWORK


@pytest.mark.django_db
def test_assign_and_unassign_employee_exact_specialization(auth_client, company):
    contract = _make_contract(
        task_templates=[
            {
                "title": "API Backend",
                "required_specialization": Specialization.BACKEND,
                "work_total": "100",
            }
        ]
    )
    accept_resp = auth_client.post(f"/api/contracts/{contract.id}/accept/")
    project_id = accept_resp.data["id"]
    task = ProjectTask.objects.get(project_id=project_id)

    employee = Employee.objects.create(
        company=company,
        name="Backend Dev",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
    )

    assign_resp = auth_client.post(
        f"/api/projects/{project_id}/assign/",
        {"task_id": task.id, "employee_id": employee.id},
        format="json",
    )
    assert assign_resp.status_code == status.HTTP_200_OK

    employee.refresh_from_db()
    task.refresh_from_db()
    assert employee.availability == EmployeeAvailability.BUSY
    assert task.status == TaskStatus.TODO
    assert Assignment.objects.filter(task=task, employee=employee).exists()

    unassign_resp = auth_client.post(
        f"/api/projects/{project_id}/unassign/",
        {"task_id": task.id, "employee_id": employee.id},
        format="json",
    )
    assert unassign_resp.status_code == status.HTTP_200_OK

    employee.refresh_from_db()
    task.refresh_from_db()
    assert employee.availability == EmployeeAvailability.AVAILABLE
    assert task.status == TaskStatus.TODO
    assert not Assignment.objects.filter(task=task, employee=employee).exists()


@pytest.mark.django_db
def test_assign_employee_adjacent_specialization_succeeds(auth_client, company):
    contract = _make_contract(
        task_templates=[
            {
                "title": "API Module",
                "required_specialization": Specialization.BACKEND,
                "work_total": "80",
            }
        ]
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    task = ProjectTask.objects.get(project_id=project_id)

    fullstack = Employee.objects.create(
        company=company,
        name="Fullstack Dev",
        specialization=Specialization.FULLSTACK,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3500.00"),
    )

    response = auth_client.post(
        f"/api/projects/{project_id}/assign/",
        {"task_id": task.id, "employee_id": fullstack.id},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert Assignment.objects.filter(task=task, employee=fullstack).exists()


@pytest.mark.django_db
def test_assign_employee_incompatible_specialization_fails(auth_client, company):
    contract = _make_contract(
        task_templates=[
            {
                "title": "Core Backend",
                "required_specialization": Specialization.BACKEND,
                "work_total": "80",
            }
        ]
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    task = ProjectTask.objects.get(project_id=project_id)

    designer = Employee.objects.create(
        company=company,
        name="UI Designer",
        specialization=Specialization.DESIGNER,
        level=EmployeeLevel.SENIOR,
        salary=Decimal("3200.00"),
    )

    response = auth_client.post(
        f"/api/projects/{project_id}/assign/",
        {"task_id": task.id, "employee_id": designer.id},
        format="json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not Assignment.objects.filter(task=task, employee=designer).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "availability",
    [EmployeeAvailability.BUSY, EmployeeAvailability.SICK],
)
def test_assign_unavailable_employee_fails(auth_client, company, availability):
    contract = _make_contract(
        task_templates=[
            {
                "title": "Frontend UI",
                "required_specialization": Specialization.FRONTEND,
                "work_total": "60",
            }
        ]
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    task = ProjectTask.objects.get(project_id=project_id)

    employee = Employee.objects.create(
        company=company,
        name="Unavailable Dev",
        specialization=Specialization.FRONTEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("2500.00"),
        availability=availability,
    )

    response = auth_client.post(
        f"/api/projects/{project_id}/assign/",
        {"task_id": task.id, "employee_id": employee.id},
        format="json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_submit_incomplete_project_fails(auth_client, company):
    contract = _make_contract()
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]

    response = auth_client.post(f"/api/projects/{project_id}/submit/")
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_submit_project_low_quality_triggers_rework_rollback_and_blocks_resubmit(
    auth_client,
    company,
):
    contract = _make_contract(
        title="Buggy Shop",
        budget=Decimal("40000.00"),
        deadline=30,
        task_templates=[
            {
                "title": "Backend API",
                "required_specialization": Specialization.BACKEND,
                "work_total": "100",
            },
            {
                "title": "QA Testing",
                "required_specialization": Specialization.QA,
                "work_total": "50",
            },
        ],
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    project = Project.objects.get(pk=project_id)

    for task in project.tasks.all():
        task.work_done = task.work_total
        task.status = TaskStatus.DONE
        task.save(update_fields=["work_done", "status"])

    project.progress = Decimal("100.0000")
    project.quality = Decimal("45.00")
    project.save(update_fields=["progress", "quality"])

    initial_balance = company.balance
    response = auth_client.post(f"/api/projects/{project.id}/submit/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["result"] == "rework_required"

    project.refresh_from_db()
    assert project.status == ProjectStatus.REWORK
    assert project.progress == Decimal("70.0000")

    tasks = list(project.tasks.order_by("id"))
    assert tasks[0].work_done == Decimal("70.0000")
    assert tasks[0].status == TaskStatus.TODO
    assert tasks[1].work_done == Decimal("35.0000")
    assert tasks[1].status == TaskStatus.TODO

    company.refresh_from_db()
    assert company.balance == initial_balance
    assert Notification.objects.filter(
        company=company,
        type=NotificationType.PENALTY,
    ).exists()

    resubmit = auth_client.post(f"/api/projects/{project.id}/submit/")
    assert resubmit.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_submit_project_high_quality_completes_and_creates_payout(
    auth_client,
    company,
):
    contract = _make_contract(
        title="Premium Portal",
        budget=Decimal("50000.00"),
        deadline=30,
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    project = Project.objects.get(pk=project_id)

    for task in project.tasks.all():
        task.work_done = task.work_total
        task.status = TaskStatus.DONE
        task.save(update_fields=["work_done", "status"])

    project.progress = Decimal("100.0000")
    project.quality = Decimal("90.00")
    project.save(update_fields=["progress", "quality"])

    initial_balance = company.balance
    response = auth_client.post(f"/api/projects/{project.id}/submit/")

    assert response.status_code == status.HTTP_200_OK
    payout = Decimal(response.data["payout"])
    assert payout >= Decimal("50000.00")

    project.refresh_from_db()
    contract.refresh_from_db()
    company.refresh_from_db()

    assert project.status == ProjectStatus.COMPLETED
    assert project.completed_at is not None
    assert contract.status == ContractStatus.COMPLETED
    assert company.completed_contracts == 1
    assert company.balance == initial_balance + payout
    assert Transaction.objects.filter(
        company=company,
        type=TransactionType.CONTRACT_PAYMENT,
        amount=payout,
    ).exists()
    assert Notification.objects.filter(
        company=company,
        type=NotificationType.PROJECT_COMPLETED,
    ).exists()


@pytest.mark.django_db
def test_other_company_cannot_view_or_submit_foreign_project(
    auth_client,
    other_auth_client,
    company,
    other_company,
):
    contract = _make_contract(title="Private Project")
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]

    get_resp = other_auth_client.get(f"/api/projects/{project_id}/")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND

    submit_resp = other_auth_client.post(f"/api/projects/{project_id}/submit/")
    assert submit_resp.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_submit_project_completed_releases_busy_employee_and_sets_idempotency_key(
    auth_client,
    company,
):
    contract = _make_contract(
        title="Release Team Project",
        budget=Decimal("40000.00"),
        deadline=30,
        task_templates=[
            {
                "title": "Backend API",
                "required_specialization": Specialization.BACKEND,
                "work_total": "100",
            }
        ],
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    project = Project.objects.get(pk=project_id)
    task = project.tasks.first()

    employee = Employee.objects.create(
        company=company,
        name="Busy Backend",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
    )
    auth_client.post(
        f"/api/projects/{project.id}/assign/",
        {"task_id": task.id, "employee_id": employee.id},
        format="json",
    )

    task.work_done = task.work_total
    task.status = TaskStatus.DONE
    task.save(update_fields=["work_done", "status"])
    project.progress = Decimal("100.0000")
    project.quality = Decimal("90.00")
    project.save(update_fields=["progress", "quality"])

    response = auth_client.post(f"/api/projects/{project.id}/submit/")
    assert response.status_code == status.HTTP_200_OK

    employee.refresh_from_db()
    assert employee.availability == EmployeeAvailability.AVAILABLE
    assert Transaction.objects.filter(
        company=company,
        idempotency_key=f"project_payment:{project.id}",
    ).exists()


@pytest.mark.django_db
def test_rework_syncs_employee_availability_and_detaches_reassigned_worker(
    auth_client,
    company,
):
    contract_1 = _make_contract(
        title="Rework Sync Project",
        budget=Decimal("30000.00"),
        deadline=30,
        task_templates=[
            {
                "title": "Backend Core",
                "required_specialization": Specialization.BACKEND,
                "work_total": "100",
            },
            {
                "title": "Frontend UI",
                "required_specialization": Specialization.FRONTEND,
                "work_total": "100",
            },
        ],
    )
    project_1_id = auth_client.post(f"/api/contracts/{contract_1.id}/accept/").data[
        "id"
    ]
    project_1 = Project.objects.get(pk=project_1_id)
    task_be, task_fe = list(project_1.tasks.order_by("id"))

    emp_a = Employee.objects.create(
        company=company,
        name="Backend A",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
        availability=EmployeeAvailability.AVAILABLE,
    )
    Assignment.objects.create(task=task_be, employee=emp_a)

    emp_b = Employee.objects.create(
        company=company,
        name="Frontend B",
        specialization=Specialization.FRONTEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("2800.00"),
        availability=EmployeeAvailability.BUSY,
    )
    Assignment.objects.create(task=task_fe, employee=emp_b)

    contract_2 = _make_contract(
        title="Second Active Project",
        company=company,
        status=ContractStatus.ACCEPTED,
    )
    project_2 = Project.objects.create(
        company=company,
        contract=contract_2,
        status=ProjectStatus.ACTIVE,
        progress=Decimal("20.0000"),
        quality=Decimal("70.00"),
        deadline=30,
    )
    other_task = ProjectTask.objects.create(
        project=project_2,
        title="Other Frontend",
        required_specialization=Specialization.FRONTEND,
        work_total=Decimal("100.0000"),
        work_done=Decimal("20.0000"),
        status=TaskStatus.IN_PROGRESS,
    )
    Assignment.objects.create(task=other_task, employee=emp_b)

    for task in (task_be, task_fe):
        task.work_done = task.work_total
        task.status = TaskStatus.DONE
        task.save(update_fields=["work_done", "status"])
    project_1.progress = Decimal("100.0000")
    project_1.quality = Decimal("40.00")
    project_1.save(update_fields=["progress", "quality"])

    response = auth_client.post(f"/api/projects/{project_1.id}/submit/")
    assert response.status_code == status.HTTP_200_OK
    assert response.data["result"] == "rework_required"

    emp_a.refresh_from_db()
    emp_b.refresh_from_db()
    task_be.refresh_from_db()
    task_fe.refresh_from_db()

    assert emp_a.availability == EmployeeAvailability.BUSY
    assert task_be.status == TaskStatus.IN_PROGRESS
    assert emp_b.availability == EmployeeAvailability.BUSY
    assert not Assignment.objects.filter(task=task_fe, employee=emp_b).exists()
    assert task_fe.status == TaskStatus.TODO


@pytest.mark.django_db
def test_submit_project_excludes_loan_disbursement_from_total_earned(
    auth_client,
    company,
):
    Transaction.objects.create(
        company=company,
        amount=Decimal("500000.00"),
        type=TransactionType.LOAN_DISBURSEMENT,
        description="Отримання кредиту #1",
        game_day=1,
        idempotency_key="loan_issue_1",
    )

    company.reputation = 90
    company.completed_contracts = 2
    company.save(update_fields=["reputation", "completed_contracts"])

    contract = _make_contract(
        title="Small Landing",
        budget=Decimal("1000.00"),
        deadline=30,
    )
    project_id = auth_client.post(f"/api/contracts/{contract.id}/accept/").data["id"]
    project = Project.objects.get(pk=project_id)

    for task in project.tasks.all():
        task.work_done = task.work_total
        task.status = TaskStatus.DONE
        task.save(update_fields=["work_done", "status"])
    project.progress = Decimal("100.0000")
    project.quality = Decimal("80.00")
    project.save(update_fields=["progress", "quality"])

    response = auth_client.post(f"/api/projects/{project.id}/submit/")
    assert response.status_code == status.HTTP_200_OK

    company.refresh_from_db()
    assert company.level == 1
