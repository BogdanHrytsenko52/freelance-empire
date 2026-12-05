from datetime import timedelta

from django.utils import timezone

from contracts.models import ChatMessage

from .models import MessageScope


class ORMChatRepository:
    def __init__(self, conversation):
        self.conversation = conversation

    def messages(self):
        return ChatMessage.objects.filter(
            messagescope__conversation=self.conversation
        ).order_by("created_at", "pk")

    def history(self, *, contract_id, player_id, limit):
        return [
            {"role": m.sender, "content": m.content}
            for m in reversed(
                list(
                    self.messages()
                    .filter(is_fallback=False)
                    .order_by("-created_at", "-pk")[:limit]
                )
            )
        ]

    def negotiation_count(self, **kwargs):
        return (
            self.messages()
            .filter(
                sender="player",
                is_fallback=False,
            )
            .count()
        )

    def request_count(self, *, player_id):
        return ChatMessage.objects.filter(
            messagescope__conversation__company=self.conversation.company,
            sender="player",
            created_at__gte=timezone.now() - timedelta(minutes=1),
        ).count()

    def append(self, *, contract_id, player_id, role, content):
        message = ChatMessage.objects.create(
            contract_id=self.conversation.contract_id,
            sender=role,
            content=content,
        )
        MessageScope.objects.create(
            message=message,
            conversation=self.conversation,
        )
        return message
