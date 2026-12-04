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
        title="API", client_name="Client", description="API", budget=10000, deadline=5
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

    with patch("ai_service.views.GroqClient.complete", side_effect=complete):
        assert auth_client.post(url, {"text": "First"}).status_code == 200
        assert auth_client.post(url, {"text": "Second"}).status_code == 200
    assert histories[0] == []
    assert histories[1][0] == {"role": "player", "content": "First"}
    result = auth_client.post(f"/api/contracts/{contract.pk}/accept/")
    assert result.status_code == 201, result.data
    contract.refresh_from_db()
    assert contract.budget == Decimal("11000")
    assert contract.company_id == company.pk


@override_settings(AI_MAX_NEGOTIATION_MESSAGES=1, AI_MAX_HISTORY_MESSAGES=1)
def test_negotiation_limit_counts_full_history(company, auth_client, contract):
    url = f"/api/contracts/{contract.pk}/chat/"
    assert auth_client.post(url, {"text": "First"}).status_code == 200
    assert auth_client.post(url, {"text": "Second"}).status_code == 400
    assert ChatMessage.objects.filter(sender="player").count() == 1


@override_settings(AI_REQUESTS_PER_MINUTE=1)
def test_rate_limit(company, auth_client, contract):
    url = f"/api/contracts/{contract.pk}/chat/"
    assert auth_client.post(url, {"text": "First"}).status_code == 200
    assert auth_client.post(url, {"text": "Second"}).status_code == 429


@pytest.mark.parametrize(
    "payload", ["not json", reply("NaN"), reply("999999"), reply(deadline=True)]
)
def test_invalid_provider_reply_falls_back(company, auth_client, contract, payload):
    with patch("ai_service.views.GroqClient.complete", return_value=payload):
        response = auth_client.post(
            f"/api/contracts/{contract.pk}/chat/", {"text": "Hi"}
        )
    assert response.status_code == 200
    assert response.data["fallback"]


@override_settings(GROQ_ENABLED=True, GROQ_API_KEY="test", GROQ_MAX_RETRIES=0)
@pytest.mark.parametrize(
    "raw", ["null", "{}", '{"choices": []}', '{"choices":[{"message":{"content":""}}]}']
)
def test_malformed_provider_envelopes(raw):
    class Transport:
        def send(self, *args):
            return raw

    with pytest.raises(AiUnavailableError):
        GroqClient(Transport()).complete(system="s", user="u")


@override_settings(GROQ_ENABLED=False)
def test_generation_persists_real_contracts_and_is_idempotent():
    from django.core.management import call_command

    call_command("generate_contracts", count=5)
    assert Contract.objects.count() == 5
    assert set(Contract.objects.values_list("difficulty", flat=True)) == {1, 2, 3, 4, 5}
    call_command("generate_contracts", count=5)
    assert Contract.objects.count() == 5
    for row in Contract.objects.all():
        row.full_clean()
        assert row.task_templates
