from datetime import timedelta

import pytest
from django.utils import timezone

from ai_service.models import Conversation
from contracts.models import Contract
from simulation.calendar import get_clock


@pytest.mark.django_db
@pytest.mark.parametrize("stored_duration", [None, 7])
def test_negotiated_duration_replaces_original_at_world_day_36(
    auth_client, company, stored_duration
):
    get_clock(now=timezone.now() - timedelta(hours=35, minutes=1))
    contract = Contract.objects.create(
        title="Seven day contract",
        client_name="Client",
        description="Scope",
        budget=5000,
        difficulty=2,
        deadline=7,
        duration_days=stored_duration,
    )
    Conversation.objects.create(
        company=company,
        contract=contract,
        proposed_budget=5500,
        proposed_deadline=9,
    )
    response = auth_client.post(f"/api/contracts/{contract.pk}/accept/")
    assert response.status_code == 201
    assert response.data["deadline"] == 45
    contract.refresh_from_db()
    assert contract.deadline == 45
    assert contract.duration_days == 9
    assert contract.budget == 5500
