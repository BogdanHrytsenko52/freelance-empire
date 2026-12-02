from decimal import Decimal

import pytest
from django.core.management import call_command
from rest_framework import status

from companies.models import Company
from employees.models import (
    Candidate,
    Employee,
    EmployeeAvailability,
    EmployeeLevel,
    EmployeeSkill,
    Specialization,
)


def _extract_results(data):
    if isinstance(data, dict) and "results" in data:
        return data["results"]
    return data


# COMPANIES


@pytest.mark.django_db
def test_create_company_requires_authentication(api_client):
    response = api_client.post(
        "/api/companies/", {"name": "Anon Studio"}, format="json"
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_create_company_success(auth_client, user):
    response = auth_client.post(
        "/api/companies/", {"name": "Pixel Forge"}, format="json"
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["name"] == "Pixel Forge"
    assert Decimal(response.data["balance"]) == Decimal("100000.00")
    assert response.data["reputation"] == 50
    assert response.data["level"] == 1
    assert Company.objects.filter(owner=user, name="Pixel Forge").exists()


@pytest.mark.django_db
def test_create_second_company_for_same_owner_fails(auth_client, company):
    response = auth_client.post(
        "/api/companies/", {"name": "Second Studio"}, format="json"
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_create_company_duplicate_name_case_insensitive_fails(
    other_auth_client, company
):
    response = other_auth_client.post(
        "/api/companies/",
        {"name": company.name.lower()},
        format="json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_get_my_company_returns_404_when_missing(auth_client):
    response = auth_client.get("/api/companies/me/")
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.django_db
def test_get_and_patch_my_company_name(auth_client, company):
    get_resp = auth_client.get("/api/companies/me/")
    assert get_resp.status_code == status.HTTP_200_OK
    assert get_resp.data["id"] == company.id

    patch_resp = auth_client.patch(
        "/api/companies/me/",
        {"name": "Renamed Empire"},
        format="json",
    )
    assert patch_resp.status_code == status.HTTP_200_OK
    assert patch_resp.data["name"] == "Renamed Empire"

    company.refresh_from_db()
    assert company.name == "Renamed Empire"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "forbidden_payload",
    [
        {"balance": "999999.00"},
        {"reputation": 100},
        {"level": 5},
        {"completed_contracts": 99},
    ],
)
def test_patch_my_company_rejects_forbidden_fields(
    auth_client,
    company,
    forbidden_payload,
):
    response = auth_client.patch("/api/companies/me/", forbidden_payload, format="json")
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    company.refresh_from_db()
    assert company.balance == Decimal("100000.00")
    assert company.reputation == 50
    assert company.level == 1
    assert company.completed_contracts == 0


# EMPLOYEES & CANDIDATES


@pytest.mark.django_db
def test_list_employees_returns_only_own_company_and_filters_by_spec(
    auth_client,
    company,
    other_company,
):
    own_be = Employee.objects.create(
        company=company,
        name="Own Backend",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
    )
    Employee.objects.create(
        company=company,
        name="Own QA",
        specialization=Specialization.QA,
        level=EmployeeLevel.JUNIOR,
        salary=Decimal("1500.00"),
    )
    Employee.objects.create(
        company=other_company,
        name="Rival Backend",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.SENIOR,
        salary=Decimal("5000.00"),
    )

    resp_all = auth_client.get("/api/employees/")
    assert resp_all.status_code == status.HTTP_200_OK
    all_items = _extract_results(resp_all.data)
    assert len(all_items) == 2

    resp_filtered = auth_client.get("/api/employees/?specialization=backend")
    assert resp_filtered.status_code == status.HTTP_200_OK
    filtered_items = _extract_results(resp_filtered.data)
    assert len(filtered_items) == 1
    assert filtered_items[0]["id"] == own_be.id


@pytest.mark.django_db
def test_list_candidates_excludes_unavailable_and_filters_by_spec(auth_client, company):
    available = Candidate.objects.create(
        name="Free Frontend",
        specialization=Specialization.FRONTEND,
        level=EmployeeLevel.MIDDLE,
        skills={"coding": 75},
        expected_salary=Decimal("2500.00"),
        is_available=True,
    )
    Candidate.objects.create(
        name="Taken Frontend",
        specialization=Specialization.FRONTEND,
        level=EmployeeLevel.SENIOR,
        skills={"coding": 90},
        expected_salary=Decimal("4500.00"),
        is_available=False,
    )
    Candidate.objects.create(
        name="Free Designer",
        specialization=Specialization.DESIGNER,
        level=EmployeeLevel.JUNIOR,
        skills={"ui_ux": 60},
        expected_salary=Decimal("1800.00"),
        is_available=True,
    )

    response = auth_client.get("/api/employees/candidates/?specialization=frontend")
    assert response.status_code == status.HTTP_200_OK
    items = _extract_results(response.data)
    assert len(items) == 1
    assert items[0]["id"] == available.id


@pytest.mark.django_db
def test_hire_candidate_success_transfers_skills_and_sets_productivity(
    auth_client,
    company,
):
    candidate = Candidate.objects.create(
        name="Senior Dev",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.SENIOR,
        skills={"coding": 92, "architecture": 85},
        expected_salary=Decimal("5000.00"),
        is_available=True,
    )
    initial_balance = company.balance

    response = auth_client.post(
        "/api/employees/hire/",
        {"candidate_id": candidate.id},
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["name"] == "Senior Dev"
    assert response.data["productivity"] == 1.4
    assert response.data["is_available"] is True

    candidate.refresh_from_db()
    assert candidate.is_available is False

    company.refresh_from_db()
    assert company.balance == initial_balance

    employee = Employee.objects.get(pk=response.data["id"])
    skills_map = dict(
        EmployeeSkill.objects.filter(employee=employee).values_list(
            "skill_type", "value"
        )
    )
    assert skills_map == {"coding": 92, "architecture": 85}


@pytest.mark.django_db
def test_hire_candidate_fails_with_insufficient_balance(auth_client, company):
    company.balance = Decimal("1000.00")
    company.save(update_fields=["balance"])

    candidate = Candidate.objects.create(
        name="Expensive Dev",
        specialization=Specialization.FULLSTACK,
        level=EmployeeLevel.SENIOR,
        skills={"coding": 90},
        expected_salary=Decimal("5000.00"),
        is_available=True,
    )

    response = auth_client.post(
        "/api/employees/hire/",
        {"candidate_id": candidate.id},
        format="json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    candidate.refresh_from_db()
    assert candidate.is_available is True
    assert Employee.objects.filter(company=company).count() == 0


@pytest.mark.django_db
def test_hire_already_hired_candidate_fails(
    auth_client, other_auth_client, company, other_company
):
    candidate = Candidate.objects.create(
        name="Popular QA",
        specialization=Specialization.QA,
        level=EmployeeLevel.MIDDLE,
        skills={"testing": 80},
        expected_salary=Decimal("2200.00"),
        is_available=True,
    )

    first = auth_client.post(
        "/api/employees/hire/",
        {"candidate_id": candidate.id},
        format="json",
    )
    assert first.status_code == status.HTTP_201_CREATED

    second = other_auth_client.post(
        "/api/employees/hire/",
        {"candidate_id": candidate.id},
        format="json",
    )
    assert second.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_fire_available_employee_success(auth_client, company):
    employee = Employee.objects.create(
        company=company,
        name="Free Worker",
        specialization=Specialization.FRONTEND,
        level=EmployeeLevel.JUNIOR,
        salary=Decimal("1500.00"),
        availability=EmployeeAvailability.AVAILABLE,
    )

    response = auth_client.post(f"/api/employees/{employee.id}/fire/")
    assert response.status_code == status.HTTP_200_OK
    assert not Employee.objects.filter(pk=employee.id).exists()


@pytest.mark.django_db
def test_fire_busy_employee_fails(auth_client, company):
    employee = Employee.objects.create(
        company=company,
        name="Busy Worker",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
        availability=EmployeeAvailability.BUSY,
    )

    response = auth_client.post(f"/api/employees/{employee.id}/fire/")
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert Employee.objects.filter(pk=employee.id).exists()


@pytest.mark.django_db
def test_fire_other_company_employee_returns_404(auth_client, company, other_company):
    rival_employee = Employee.objects.create(
        company=other_company,
        name="Rival Worker",
        specialization=Specialization.QA,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("2500.00"),
    )

    response = auth_client.post(f"/api/employees/{rival_employee.id}/fire/")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert Employee.objects.filter(pk=rival_employee.id).exists()


@pytest.mark.django_db
def test_seed_candidates_command_is_idempotent():
    call_command("seed_candidates")
    first_count = Candidate.objects.count()
    assert first_count >= 15

    call_command("seed_candidates")
    assert Candidate.objects.count() == first_count
