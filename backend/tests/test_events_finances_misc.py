from decimal import Decimal

import pytest
from django.db import IntegrityError
from rest_framework import status

from companies.models import Company
from contracts.models import Contract, ContractStatus
from employees.models import (
    Employee,
    EmployeeAvailability,
    EmployeeLevel,
    Specialization,
)
from events.models import (
    CompanyEvent,
    EventChoice,
    EventEffect,
    EventEffectType,
    EventKind,
    EventStatus,
    EventTemplate,
)
from events.services import DEFAULT_SICK_DAYS
from finances.models import Transaction, TransactionType
from notifications.models import Notification, NotificationType
from projects.models import Assignment, Project, ProjectStatus, ProjectTask, TaskStatus


def _extract_results(data):
    if isinstance(data, dict) and "results" in data:
        return data["results"]
    return data


def _make_event_setup(
    *,
    company: Company,
    code: str,
    title: str = "Тестовий івент",
    kind: str = EventKind.NEUTRAL,
    status_val: str = EventStatus.PENDING,
    started_day: int = 1,
    expires_day: int = 10,
) -> tuple[CompanyEvent, EventChoice]:
    template = EventTemplate.objects.create(
        code=code,
        title=title,
        description="Опис тестового івенту",
        kind=kind,
    )
    choice = EventChoice.objects.create(
        template=template,
        code="opt_a",
        text="Обрати варіант A",
    )
    event = CompanyEvent.objects.create(
        company=company,
        template=template,
        started_day=started_day,
        expires_day=expires_day,
        status=status_val,
    )
    return event, choice


# EVENTS


@pytest.mark.django_db
def test_events_list_and_history_separation(auth_client, company, other_company):
    pending_ev, _ = _make_event_setup(
        company=company,
        code="ev_pending",
        status_val=EventStatus.PENDING,
    )
    resolved_ev, _ = _make_event_setup(
        company=company,
        code="ev_resolved",
        status_val=EventStatus.RESOLVED,
    )
    expired_ev, _ = _make_event_setup(
        company=company,
        code="ev_expired",
        status_val=EventStatus.EXPIRED,
    )
    _make_event_setup(
        company=other_company,
        code="ev_rival",
        status_val=EventStatus.PENDING,
    )

    active_resp = auth_client.get("/api/events/")
    assert active_resp.status_code == status.HTTP_200_OK
    active_ids = {item["id"] for item in _extract_results(active_resp.data)}
    assert active_ids == {pending_ev.id}

    history_resp = auth_client.get("/api/events/history/")
    assert history_resp.status_code == status.HTTP_200_OK
    history_ids = {item["id"] for item in _extract_results(history_resp.data)}
    assert history_ids == {resolved_ev.id, expired_ev.id}


@pytest.mark.django_db
def test_choose_event_balance_and_reputation_effects(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 3)

    event, choice = _make_event_setup(company=company, code="ev_bonus", expires_day=10)
    EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.BALANCE,
        value=Decimal("5000.00"),
        description="Премія за виступ на конференції",
    )
    EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.REPUTATION,
        value=Decimal("80.00"),
        description="Стрибок репутації",
    )

    initial_balance = company.balance
    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["event"]["status"] == EventStatus.RESOLVED
    assert len(response.data["effects"]) == 2

    company.refresh_from_db()
    assert company.balance == initial_balance + Decimal("5000.00")
    assert company.reputation == 100

    assert Transaction.objects.filter(
        company=company,
        type=TransactionType.EVENT_REWARD,
        amount=Decimal("5000.00"),
        game_day=3,
    ).exists()


@pytest.mark.django_db
def test_choose_event_employee_sick_sets_availability_and_sick_until_day(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 5)

    employee = Employee.objects.create(
        company=company,
        name="Healthy Dev",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
        availability=EmployeeAvailability.AVAILABLE,
    )
    event, choice = _make_event_setup(company=company, code="ev_flu", expires_day=10)
    EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.EMPLOYEE_SICK,
        value=Decimal("1.00"),
    )

    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK

    employee.refresh_from_db()
    assert employee.availability == EmployeeAvailability.SICK
    assert employee.sick_until_day == 5 + DEFAULT_SICK_DAYS


@pytest.mark.django_db
def test_choose_event_task_progress_updates_single_task_and_project_progress(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 2)

    contract = Contract.objects.create(
        company=company,
        client_name="Client",
        title="CRM",
        description="CRM system",
        budget=Decimal("30000.00"),
        difficulty=1,
        deadline=20,
        status=ContractStatus.ACCEPTED,
    )
    project = Project.objects.create(
        company=company,
        contract=contract,
        status=ProjectStatus.ACTIVE,
        progress=Decimal("0.0000"),
        quality=Decimal("70.00"),
        deadline=20,
    )
    task_1 = ProjectTask.objects.create(
        project=project,
        title="Backend",
        required_specialization=Specialization.BACKEND,
        work_total=Decimal("100.0000"),
        work_done=Decimal("0.0000"),
        status=TaskStatus.TODO,
    )
    task_2 = ProjectTask.objects.create(
        project=project,
        title="Frontend",
        required_specialization=Specialization.FRONTEND,
        work_total=Decimal("100.0000"),
        work_done=Decimal("0.0000"),
        status=TaskStatus.TODO,
    )

    event, choice = _make_event_setup(
        company=company,
        code="ev_task_boost",
        expires_day=10,
    )
    EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.TASK_PROGRESS,
        value=Decimal("50.00"),
    )

    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK

    task_1.refresh_from_db()
    task_2.refresh_from_db()
    project.refresh_from_db()

    assert task_1.work_done == Decimal("50.0000")
    assert task_2.work_done == Decimal("0.0000")
    assert project.progress == Decimal("25.0000")


@pytest.mark.django_db
def test_choose_event_project_progress_updates_all_tasks_and_clamps_to_zero(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 2)

    contract = Contract.objects.create(
        company=company,
        client_name="Client",
        title="Portal",
        description="Web portal",
        budget=Decimal("30000.00"),
        difficulty=1,
        deadline=20,
        status=ContractStatus.ACCEPTED,
    )
    project = Project.objects.create(
        company=company,
        contract=contract,
        status=ProjectStatus.ACTIVE,
        progress=Decimal("10.0000"),
        quality=Decimal("70.00"),
        deadline=20,
    )
    task_1 = ProjectTask.objects.create(
        project=project,
        title="API",
        required_specialization=Specialization.BACKEND,
        work_total=Decimal("100.0000"),
        work_done=Decimal("10.0000"),
        status=TaskStatus.TODO,
    )
    task_2 = ProjectTask.objects.create(
        project=project,
        title="UI",
        required_specialization=Specialization.FRONTEND,
        work_total=Decimal("100.0000"),
        work_done=Decimal("10.0000"),
        status=TaskStatus.TODO,
    )

    event, choice = _make_event_setup(
        company=company,
        code="ev_proj_rollback",
        expires_day=10,
    )
    EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.PROJECT_PROGRESS,
        value=Decimal("-30.00"),
    )

    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK

    task_1.refresh_from_db()
    task_2.refresh_from_db()
    project.refresh_from_db()

    assert task_1.work_done == Decimal("0.0000")
    assert task_2.work_done == Decimal("0.0000")
    assert project.progress == Decimal("0.0000")


@pytest.mark.django_db
def test_choose_expired_event_returns_400_and_persists_expired_status(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 15)

    event, choice = _make_event_setup(
        company=company,
        code="ev_old",
        started_day=1,
        expires_day=5,
    )

    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST

    event.refresh_from_db()
    assert event.status == EventStatus.EXPIRED


@pytest.mark.django_db
def test_choose_event_rejects_foreign_choice_and_double_resolve(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 2)

    event_1, choice_1 = _make_event_setup(company=company, code="ev_1", expires_day=10)
    _, other_choice = _make_event_setup(company=company, code="ev_2", expires_day=10)

    wrong_resp = auth_client.post(
        f"/api/events/{event_1.id}/choose/",
        {"choice_id": other_choice.id},
        format="json",
    )
    assert wrong_resp.status_code == status.HTTP_400_BAD_REQUEST

    ok_resp = auth_client.post(
        f"/api/events/{event_1.id}/choose/",
        {"choice_id": choice_1.id},
        format="json",
    )
    assert ok_resp.status_code == status.HTTP_200_OK

    repeat_resp = auth_client.post(
        f"/api/events/{event_1.id}/choose/",
        {"choice_id": choice_1.id},
        format="json",
    )
    assert repeat_resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_choose_other_company_event_returns_404(
    auth_client,
    company,
    other_company,
):
    rival_event, rival_choice = _make_event_setup(
        company=other_company,
        code="ev_rival_secret",
        expires_day=10,
    )

    response = auth_client.post(
        f"/api/events/{rival_event.id}/choose/",
        {"choice_id": rival_choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


# FINANCES


@pytest.mark.django_db
def test_transactions_list_filters_and_company_isolation(
    auth_client,
    company,
    other_company,
):
    tx_income = Transaction.objects.create(
        company=company,
        amount=Decimal("20000.00"),
        type=TransactionType.CONTRACT_PAYMENT,
        description="Оплата контракту",
        game_day=2,
    )
    Transaction.objects.create(
        company=company,
        amount=Decimal("-3000.00"),
        type=TransactionType.SALARY,
        description="Зарплата",
        game_day=3,
    )
    Transaction.objects.create(
        company=other_company,
        amount=Decimal("50000.00"),
        type=TransactionType.CONTRACT_PAYMENT,
        description="Чужа оплата",
        game_day=2,
    )

    resp_all = auth_client.get("/api/transactions/")
    assert resp_all.status_code == status.HTTP_200_OK
    assert len(_extract_results(resp_all.data)) == 2

    resp_filtered = auth_client.get(
        "/api/transactions/?type=contract_payment&game_day=2"
    )
    assert resp_filtered.status_code == status.HTTP_200_OK
    items = _extract_results(resp_filtered.data)
    assert len(items) == 1
    assert items[0]["id"] == tx_income.id

    resp_invalid = auth_client.get("/api/transactions/?game_day=invalid")
    assert resp_invalid.status_code == status.HTTP_200_OK
    assert _extract_results(resp_invalid.data) == []


@pytest.mark.django_db
def test_company_finance_summary_empty_and_populated(auth_client, company):
    empty_resp = auth_client.get("/api/companies/me/finance/")
    assert empty_resp.status_code == status.HTTP_200_OK
    assert Decimal(empty_resp.data["total_income"]) == Decimal("0.00")
    assert Decimal(empty_resp.data["total_expenses"]) == Decimal("0.00")
    assert Decimal(empty_resp.data["net_profit"]) == Decimal("0.00")
    assert empty_resp.data["daily_stats"] == []

    Transaction.objects.create(
        company=company,
        amount=Decimal("10000.00"),
        type=TransactionType.CONTRACT_PAYMENT,
        game_day=1,
    )
    Transaction.objects.create(
        company=company,
        amount=Decimal("-2500.00"),
        type=TransactionType.SALARY,
        game_day=1,
    )
    Transaction.objects.create(
        company=company,
        amount=Decimal("-1000.00"),
        type=TransactionType.OPERATING_EXPENSE,
        game_day=2,
    )

    resp = auth_client.get("/api/companies/me/finance/")
    assert resp.status_code == status.HTTP_200_OK
    assert Decimal(resp.data["total_income"]) == Decimal("10000.00")
    assert Decimal(resp.data["total_expenses"]) == Decimal("3500.00")
    assert Decimal(resp.data["net_profit"]) == Decimal("6500.00")
    assert len(resp.data["daily_stats"]) == 2
    assert resp.data["daily_stats"][0]["game_day"] == 1
    assert Decimal(resp.data["daily_stats"][0]["net"]) == Decimal("7500.00")


@pytest.mark.django_db
def test_transaction_idempotency_key_unique_and_allows_nulls(company):
    Transaction.objects.create(
        company=company,
        amount=Decimal("100.00"),
        type=TransactionType.EVENT_REWARD,
        game_day=1,
        idempotency_key=None,
    )
    Transaction.objects.create(
        company=company,
        amount=Decimal("200.00"),
        type=TransactionType.EVENT_REWARD,
        game_day=1,
        idempotency_key=None,
    )
    Transaction.objects.create(
        company=company,
        amount=Decimal("-500.00"),
        type=TransactionType.SALARY,
        game_day=1,
        idempotency_key="salary:company:1:day:1",
    )

    with pytest.raises(IntegrityError):
        Transaction.objects.create(
            company=company,
            amount=Decimal("-500.00"),
            type=TransactionType.SALARY,
            game_day=1,
            idempotency_key="salary:company:1:day:1",
        )


@pytest.mark.django_db
def test_choose_event_balance_sets_idempotency_key(auth_client, company, monkeypatch):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 4)

    event, choice = _make_event_setup(company=company, code="ev_idem", expires_day=10)
    effect = EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.BALANCE,
        value=Decimal("-1200.00"),
        description="Позапланові витрати",
    )

    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert Transaction.objects.filter(
        company=company,
        idempotency_key=f"event:{event.id}:effect:{effect.id}",
        type=TransactionType.EVENT_COST,
        amount=Decimal("-1200.00"),
    ).exists()


@pytest.mark.django_db
def test_choose_event_task_progress_completing_task_releases_busy_employee(
    auth_client,
    company,
    monkeypatch,
):
    monkeypatch.setattr("events.services.current_game_day", lambda _clock: 3)

    contract = Contract.objects.create(
        company=company,
        client_name="Client",
        title="Fast App",
        description="App",
        budget=Decimal("20000.00"),
        difficulty=1,
        deadline=20,
        status=ContractStatus.ACCEPTED,
    )
    project = Project.objects.create(
        company=company,
        contract=contract,
        status=ProjectStatus.ACTIVE,
        progress=Decimal("80.0000"),
        quality=Decimal("75.00"),
        deadline=20,
    )
    task = ProjectTask.objects.create(
        project=project,
        title="API",
        required_specialization=Specialization.BACKEND,
        work_total=Decimal("100.0000"),
        work_done=Decimal("80.0000"),
        status=TaskStatus.IN_PROGRESS,
    )
    employee = Employee.objects.create(
        company=company,
        name="Backend Worker",
        specialization=Specialization.BACKEND,
        level=EmployeeLevel.MIDDLE,
        salary=Decimal("3000.00"),
        availability=EmployeeAvailability.BUSY,
    )
    Assignment.objects.create(task=task, employee=employee)

    event, choice = _make_event_setup(
        company=company,
        code="ev_finish_task",
        expires_day=10,
    )
    EventEffect.objects.create(
        choice=choice,
        effect_type=EventEffectType.TASK_PROGRESS,
        value=Decimal("25.00"),
    )

    response = auth_client.post(
        f"/api/events/{event.id}/choose/",
        {"choice_id": choice.id},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK

    task.refresh_from_db()
    employee.refresh_from_db()
    assert task.status == TaskStatus.DONE
    assert task.work_done == Decimal("100.0000")
    assert employee.availability == EmployeeAvailability.AVAILABLE


# NOTIFICATIONS


@pytest.mark.django_db
def test_notifications_list_filters_and_mark_read_idempotent(
    auth_client,
    company,
    other_company,
):
    n_unread = Notification.objects.create(
        company=company,
        title="Новий івент",
        text="Подія чекає на рішення",
        type=NotificationType.NEW_EVENT,
        is_read=False,
    )
    Notification.objects.create(
        company=company,
        title="Виплата",
        text="Отримано оплату",
        type=NotificationType.PAYOUT,
        is_read=True,
    )
    Notification.objects.create(
        company=other_company,
        title="Чуже сповіщення",
        text="Не має бути видно",
        type=NotificationType.NEW_EVENT,
        is_read=False,
    )

    unread_resp = auth_client.get("/api/notifications/?is_read=false")
    assert unread_resp.status_code == status.HTTP_200_OK
    unread_items = _extract_results(unread_resp.data)
    assert len(unread_items) == 1
    assert unread_items[0]["id"] == n_unread.id

    read_resp = auth_client.post(f"/api/notifications/{n_unread.id}/read/")
    assert read_resp.status_code == status.HTTP_200_OK
    assert read_resp.data["is_read"] is True

    repeat_resp = auth_client.post(f"/api/notifications/{n_unread.id}/read/")
    assert repeat_resp.status_code == status.HTTP_200_OK
    assert repeat_resp.data["is_read"] is True


@pytest.mark.django_db
def test_mark_read_other_company_notification_returns_404(
    auth_client,
    company,
    other_company,
):
    rival_note = Notification.objects.create(
        company=other_company,
        title="Rival Note",
        text="Secret",
        type=NotificationType.PENALTY,
    )

    response = auth_client.post(f"/api/notifications/{rival_note.id}/read/")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# LEADERBOARD


@pytest.mark.django_db
def test_leaderboard_default_ordering_custom_sort_and_invalid_sort_fallback(
    auth_client,
    make_user,
    company,
    other_company,
):
    third_user = make_user(username="third_player", email="third@example.com")
    third_company = Company.objects.create(
        owner=third_user,
        name="Top Capital Corp",
        balance=Decimal("500000.00"),
        reputation=40,
        completed_contracts=2,
    )

    company.reputation = 90
    company.balance = Decimal("120000.00")
    company.completed_contracts = 1
    company.save(update_fields=["reputation", "balance", "completed_contracts"])

    other_company.reputation = 70
    other_company.balance = Decimal("200000.00")
    other_company.completed_contracts = 10
    other_company.save(update_fields=["reputation", "balance", "completed_contracts"])

    resp_default = auth_client.get("/api/leaderboard/")
    assert resp_default.status_code == status.HTTP_200_OK
    default_items = _extract_results(resp_default.data)
    assert [item["company_id"] for item in default_items] == [
        company.id,
        other_company.id,
        third_company.id,
    ]
    assert [item["place"] for item in default_items] == [1, 2, 3]

    resp_balance = auth_client.get("/api/leaderboard/?ordering=balance")
    assert resp_balance.status_code == status.HTTP_200_OK
    balance_items = _extract_results(resp_balance.data)
    assert [item["company_id"] for item in balance_items] == [
        third_company.id,
        other_company.id,
        company.id,
    ]

    resp_contracts = auth_client.get("/api/leaderboard/?sort=completed_contracts")
    assert resp_contracts.status_code == status.HTTP_200_OK
    contract_items = _extract_results(resp_contracts.data)
    assert contract_items[0]["company_id"] == other_company.id

    resp_invalid = auth_client.get("/api/leaderboard/?ordering=owner__password")
    assert resp_invalid.status_code == status.HTTP_200_OK
    invalid_items = _extract_results(resp_invalid.data)
    assert invalid_items[0]["company_id"] == company.id
