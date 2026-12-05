import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import connection
from django.test import override_settings

from ai_service.groq_client import AiUnavailableError, GroqClient
from contracts.models import ChatMessage, Contract

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def contract():
    return Contract.objects.create(
        title="API",
        client_name="Client",
        description="API",
        budget=10000,
        deadline=5,
    )


def reply(budget="11000", deadline=6):
    return json.dumps(
        {
            "message": "Agreed",
            "action": "counter_offer",
            "proposed_budget": budget,
            "proposed_deadline": deadline,
        }
    )


@override_settings(GROQ_ENABLED=False)
def test_fallback_history_and_isolation(
    company, other_company, auth_client, other_auth_client, contract
):
    url = f"/api/contracts/{contract.pk}/chat/"
    response = auth_client.post(url, {"text": "Hello"}, format="json")
    assert response.status_code == 200, response.data
    assert response.data["fallback"]
    assert len(response.data["messages"]) == 2
    assert other_auth_client.get(url).data["messages"] == []
    assert ChatMessage.objects.count() == 2
    contract.refresh_from_db()
    assert contract.budget == Decimal("10000")
    assert contract.company_id is None


def test_history_sent_without_open_transaction(company, auth_client, contract):
    url = f"/api/contracts/{contract.pk}/chat/"
    histories = []

    def complete(**kwargs):
        assert not connection.in_atomic_block
        histories.append(kwargs["history"])
        return reply()

    with patch(
        "ai_service.views.GroqClient.complete",
        side_effect=complete,
    ):
        assert auth_client.post(url, {"text": "First"}).status_code == 200

        assert auth_client.post(url, {"text": "Second"}).status_code == 200

    assert histories[0] == []
    assert histories[1][0] == {
        "role": "player",
        "content": "First",
    }

    result = auth_client.post(f"/api/contracts/{contract.pk}/accept/")

    assert result.status_code == 201, result.data

    contract.refresh_from_db()
    assert contract.budget == Decimal("11000")
    assert contract.company_id == company.pk


@override_settings(
    AI_MAX_NEGOTIATION_MESSAGES=1,
    AI_MAX_HISTORY_MESSAGES=1,
    AI_REQUESTS_PER_MINUTE=10,
)
def test_negotiation_limit_counts_full_history(company, auth_client, contract):
    url = f"/api/contracts/{contract.pk}/chat/"

    with patch(
        "ai_service.views.GroqClient.complete",
        return_value=reply(),
    ):
        assert auth_client.post(url, {"text": "First"}).status_code == 200

        assert auth_client.post(url, {"text": "Second"}).status_code == 400

    assert ChatMessage.objects.filter(sender="player").count() == 1


@override_settings(AI_REQUESTS_PER_MINUTE=1)
def test_rate_limit(company, auth_client, contract):
    url = f"/api/contracts/{contract.pk}/chat/"

    with patch(
        "ai_service.views.GroqClient.complete",
        return_value=reply(),
    ):
        assert auth_client.post(url, {"text": "First"}).status_code == 200

        assert auth_client.post(url, {"text": "Second"}).status_code == 429


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        reply("NaN"),
        reply(deadline=True),
    ],
)
def test_invalid_provider_reply_falls_back(company, auth_client, contract, payload):
    with patch(
        "ai_service.views.GroqClient.complete",
        return_value=payload,
    ):
        response = auth_client.post(
            f"/api/contracts/{contract.pk}/chat/",
            {"text": "Hi"},
        )

    assert response.status_code == 200
    assert response.data["fallback"]
    assert response.data["proposal"] is None

    contract.refresh_from_db()
    assert contract.budget == Decimal("10000")
    assert contract.deadline == 5


@pytest.mark.parametrize(
    "payload",
    [
        reply("999999"),
        reply("100"),
        reply(deadline=100),
        reply(deadline=1),
    ],
)
@override_settings(
    AI_REQUESTS_PER_MINUTE=10,
    AI_MAX_NEGOTIATION_MESSAGES=10,
)
def test_out_of_bounds_offer_preserves_previous_proposal(
    company, auth_client, contract, payload
):
    url = f"/api/contracts/{contract.pk}/chat/"

    with patch(
        "ai_service.views.GroqClient.complete",
        side_effect=[reply("11000", 6), payload],
    ):
        first = auth_client.post(url, {"text": "First offer"})

        assert first.status_code == 200
        assert not first.data["fallback"]

        previous_proposal = first.data["proposal"]

        assert Decimal(previous_proposal["budget"]) == Decimal("11000")

        assert previous_proposal["deadline"] == 6

        second = auth_client.post(url, {"text": "Change conditions"})

    assert second.status_code == 200
    assert not second.data["fallback"]
    assert second.data["proposal"] == previous_proposal
    assert not second.data["messages"][-1]["is_fallback"]

    assert second.data["negotiations_left"] == first.data["negotiations_left"] - 1

    contract.refresh_from_db()
    assert contract.budget == Decimal("10000")
    assert contract.deadline == 5
    assert contract.company_id is None


@override_settings(
    GROQ_ENABLED=True,
    GROQ_API_KEY="test",
    GROQ_MAX_RETRIES=0,
)
@pytest.mark.parametrize(
    "raw",
    [
        "null",
        "{}",
        '{"choices": []}',
        '{"choices":[{"message":{"content":""}}]}',
    ],
)
def test_malformed_provider_envelopes(raw):
    class Transport:
        def send(self, *args):
            return raw

    with pytest.raises(AiUnavailableError):
        GroqClient(Transport()).complete(
            system="s",
            user="u",
        )


@override_settings(GROQ_ENABLED=False)
def test_generation_persists_real_contracts_and_is_idempotent():
    from django.core.management import call_command

    call_command("generate_contracts", count=5)

    assert Contract.objects.count() == 5

    assert set(
        Contract.objects.values_list(
            "difficulty",
            flat=True,
        )
    ) == {1, 2, 3, 4, 5}

    call_command("generate_contracts", count=5)

    assert Contract.objects.count() == 5

    for row in Contract.objects.all():
        row.full_clean()
        assert row.task_templates


@override_settings(
    GROQ_ENABLED=False,
    AI_AVAILABLE_CONTRACT_LIMIT=50,
)
def test_generation_weighted_distribution_and_ranges():
    from django.core.management import call_command

    from ai_service.management.commands.generate_contracts import (
        DIFFICULTY_SETTINGS,
        DIFFICULTY_WEIGHTS,
    )

    call_command(
        "generate_contracts",
        count=50,
        ai_count=0,
    )

    assert Contract.objects.count() == 50

    for level, expected_count in DIFFICULTY_WEIGHTS.items():
        rows = Contract.objects.filter(difficulty=level)

        assert rows.count() == expected_count

        min_budget, max_budget, min_days, max_days = DIFFICULTY_SETTINGS[level]

        for row in rows:
            assert min_budget <= row.budget <= max_budget
            assert min_days <= row.deadline <= max_days
            assert row.duration_days == row.deadline
            assert row.budget % 100 == 0

            row.full_clean()
            assert row.task_templates

    call_command(
        "generate_contracts",
        count=50,
        ai_count=0,
    )

    assert Contract.objects.count() == 50
