import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound, ValidationError, Throttled
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsPlayer
from companies.permissions import HasCompany
from companies.models import Company
from contracts.models import Contract
from contracts.services import accept_contract
from projects.serializers import ProjectSerializer
from .models import Conversation
from .repositories import ORMChatRepository
from .groq_client import GroqClient, AiUnavailableError
from .prompts import NPC_SYSTEM_PROMPT, npc_prompt
from .chat import NpcContext, fallback_reply
from .validators import NegotiationBounds, parse_npc_reply, validate_message


class ChatInput(serializers.Serializer):
    text = serializers.CharField()


class ChatOutput(serializers.Serializer):
    messages = serializers.ListField(child=serializers.DictField())
    proposal = serializers.DictField(allow_null=True)
    negotiations_left = serializers.IntegerField()
    max_message_length = serializers.IntegerField()
    fallback = serializers.BooleanField()


def available_contract(company, pk):
    try:
        contract = Contract.objects.get(pk=pk)
    except Contract.DoesNotExist:
        raise NotFound()
    if contract.company_id not in (None, company.pk) or contract.status not in ("available", "negotiating"):
        raise NotFound("Contract is unavailable for negotiation.")
    return contract


def chat_state(conversation):
    repo = ORMChatRepository(conversation)
    messages = list(repo.messages())
    return {"messages": [{"id": m.pk, "sender": m.sender, "text": m.content,
        "created_at": m.created_at, "is_fallback": m.is_fallback} for m in messages],
        "proposal": {"budget": str(conversation.proposed_budget), "deadline": conversation.proposed_deadline} if conversation.proposed_budget is not None else None,
        "negotiations_left": max(0, settings.AI_MAX_NEGOTIATION_MESSAGES - repo.negotiation_count()),
        "max_message_length": settings.AI_MAX_MESSAGE_LENGTH,
        "fallback": bool(messages and messages[-1].is_fallback)}


class ContractChatView(APIView):
    permission_classes = [IsPlayer, HasCompany]

    @extend_schema(responses=ChatOutput)
    def get(self, request, pk):
        company = request.user.company
        contract = available_contract(company, pk)
        conversation, _ = Conversation.objects.get_or_create(company=company, contract=contract)
        return Response(chat_state(conversation))

    @extend_schema(request=ChatInput, responses=ChatOutput)
    def post(self, request, pk):
        try:
            text = validate_message(request.data.get("text"), max_length=settings.AI_MAX_MESSAGE_LENGTH)
        except ValueError as error:
            raise ValidationError(str(error))
        company = request.user.company
        token = uuid.uuid4()
        with transaction.atomic():
            Company.objects.filter(pk=company.pk).update(balance=F("balance"))
            contract = available_contract(company, pk)
            conversation, _ = Conversation.objects.get_or_create(company=company, contract=contract)
            repo = ORMChatRepository(conversation)
            now = timezone.now()
            if conversation.pending_until and conversation.pending_until > now:
                raise Throttled(detail="A reply is already being generated.")
            if repo.request_count(player_id=str(request.user.pk)) >= settings.AI_REQUESTS_PER_MINUTE:
                raise Throttled(wait=60)
            if repo.negotiation_count() >= settings.AI_MAX_NEGOTIATION_MESSAGES:
                raise ValidationError("Negotiation limit exhausted.")
            history = repo.history(contract_id=str(pk), player_id=str(request.user.pk), limit=settings.AI_MAX_HISTORY_MESSAGES)
            repo.append(contract_id=str(pk), player_id=str(request.user.pk), role="player", content=text)
            conversation.request_token = token
            conversation.pending_until = now + timedelta(seconds=(settings.GROQ_TIMEOUT_SECONDS + 2) * (settings.GROQ_MAX_RETRIES + 1) + 30)
            conversation.save(update_fields=["request_token", "pending_until"])
        bounds = NegotiationBounds(contract.budget * Decimal("0.8"), contract.budget * Decimal("1.2"), max(1, contract.deadline - 2), contract.deadline + 2)
        context = NpcContext(str(pk), contract.client_name, contract.title, contract.client_personality, contract.requirements, bounds)
        fallback = False
        try:
            # No SQLite transaction remains open during the provider request.
            raw = GroqClient().complete(system=NPC_SYSTEM_PROMPT,
                user=npc_prompt(name=context.name, company=context.company,
                    personality=context.personality, requirements=context.requirements)
                    + f"\nBudget bounds: {bounds.minimum_budget}..{bounds.maximum_budget}; deadline: {bounds.minimum_deadline}..{bounds.maximum_deadline}\nPlayer: {text}",
                history=history)
            reply = parse_npc_reply(raw, bounds=bounds)
        except (AiUnavailableError, ValueError):
            reply = fallback_reply(context)
            fallback = True
        with transaction.atomic():
            Company.objects.filter(pk=company.pk).update(balance=F("balance"))
            conversation.refresh_from_db()
            if conversation.request_token != token:
                raise ValidationError("This request has expired.")
            conversation.pending_until = None
            conversation.request_token = None
            conversation.save(update_fields=["pending_until", "request_token"])
            # A different player may have accepted while the network was in flight.
            available_contract(company, pk)
            repo.append(contract_id=str(pk), player_id=str(request.user.pk), role="npc", content=reply.message)
            last = repo.messages().last()
            last.is_fallback = fallback
            last.save(update_fields=["is_fallback"])
            if reply.proposed_budget is not None and reply.proposed_deadline is not None:
                conversation.proposed_budget = reply.proposed_budget
                conversation.proposed_deadline = reply.proposed_deadline
                conversation.save(update_fields=["proposed_budget", "proposed_deadline"])
        return Response(chat_state(conversation))


class NegotiatedAcceptView(APIView):
    permission_classes = [IsPlayer, HasCompany]

    @extend_schema(request=None, responses=ProjectSerializer)
    def post(self, request, pk):
        company = request.user.company
        with transaction.atomic():
            Company.objects.filter(pk=company.pk).update(balance=F("balance"))
            contract = available_contract(company, pk)
            conversation = Conversation.objects.filter(company=company, contract=contract).first()
            if conversation and conversation.pending_until and conversation.pending_until > timezone.now():
                raise ValidationError("Wait for the pending reply.")
            if conversation and conversation.proposed_budget is not None:
                contract.budget = conversation.proposed_budget
                contract.deadline = conversation.proposed_deadline
                contract.save(update_fields=["budget", "deadline"])
            project = accept_contract(company=company, contract_id=pk)
        return Response(ProjectSerializer(project).data, status=201)
