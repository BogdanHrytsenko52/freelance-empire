from django.db import models


class Conversation(models.Model):
    contract = models.ForeignKey("contracts.Contract", on_delete=models.CASCADE)
    company = models.ForeignKey("companies.Company", on_delete=models.CASCADE)
    proposed_budget = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    proposed_deadline = models.PositiveIntegerField(null=True)
    pending_until = models.DateTimeField(null=True)
    request_token = models.UUIDField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["contract", "company"], name="ai_company_conversation"
            )
        ]

    def __str__(self) -> str:
        return f"Conversation(contract={self.contract_id}, company={self.company_id})"


class MessageScope(models.Model):
    """Ownership metadata for the existing contracts.ChatMessage (no duplicate text)."""

    message = models.OneToOneField("contracts.ChatMessage", on_delete=models.CASCADE)
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="scoped_messages"
    )

    def __str__(self) -> str:
        return f"MessageScope(message={self.message_id}, conversation={self.conversation_id})"


class GeneratedContractSlot(models.Model):
    key = models.CharField(max_length=128, unique=True)
    contract = models.OneToOneField("contracts.Contract", on_delete=models.PROTECT)

    def __str__(self) -> str:
        return self.key
