
import json
import logging
import math
import re
import time

from dataclasses import dataclass
from typing import Protocol
from urllib import error, request

from django.conf import settings

from .prompts import NPC_SYSTEM_PROMPT, CONTRACT_SYSTEM_PROMPT


logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

GPT_OSS_MODELS = {
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
}

RETRYABLE_HTTP_CODES = {408, 429, 498, 500, 502, 503, 504}

RETRYABLE_GENERATION_CODES = {
    "json_validate_failed",
    "json_validation_failed",
    "invalid_json",
}

MAX_RETRY_DELAY = 2.0

CONTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description": {"type": "string"},
        "client_story": {"type": "string"},
        "company_name": {"type": "string"},
        "client_name": {"type": "string"},
        "requirements": {
            "type": "array",
            "items": {"type": "string"},
        },
        "npc_personality": {
            "type": "string",
            "enum": [
                "demanding",
                "friendly",
                "frugal",
                "impatient",
                "pedantic",
                "flexible",
            ],
        },
    },
    "required": [
        "title",
        "description",
        "client_story",
        "company_name",
        "client_name",
        "requirements",
        "npc_personality",
    ],
    "additionalProperties": False,
}

NPC_SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "action": {
            "type": "string",
            "enum": [
                "none",
                "counter_offer",
                "accept_offer",
                "reject_offer",
            ],
        },
        "proposed_budget": {"type": ["number", "null"]},
        "proposed_deadline": {"type": ["integer", "null"]},
    },
    "required": [
        "message",
        "action",
        "proposed_budget",
        "proposed_deadline",
    ],
    "additionalProperties": False,
}


class AiUnavailableError(RuntimeError):
    pass


class HttpTransport(Protocol):
    def send(self, payload: bytes, headers: dict[str, str], timeout: int) -> str: ...


class UrllibTransport:
    def send(self, payload: bytes, headers: dict[str, str], timeout: int) -> str:
        req = request.Request(
            GROQ_URL,
            data=payload,
            headers=headers,
            method="POST",
        )

        with request.urlopen(req, timeout=timeout) as response:
            return response.read().decode("utf-8")


def get_response_format(system: str, model: str) -> dict:
    if model not in GPT_OSS_MODELS:
        return {"type": "json_object"}

    if system.startswith(CONTRACT_SYSTEM_PROMPT):
        schema_name = "freelance_contract"
        schema = CONTRACT_SCHEMA

    elif system.startswith(NPC_SYSTEM_PROMPT):
        schema_name = "npc_negotiation"
        schema = NPC_SCHEMA

    else:
        return {"type": "json_object"}

    return {
        "type": "json_schema",
        "json_schema": {
            "name": schema_name,
            "strict": True,
            "schema": schema,
        },
    }


def safe_error_identifier(value) -> str:
    if isinstance(value, str) and re.fullmatch(
        r"[a-zA-Z0-9_.-]{1,80}", value
    ):
        return value

    return "unknown"


def read_error_details(exc: error.HTTPError) -> dict:
    try:
        payload = json.loads(exc.read(65536).decode("utf-8"))

        if not isinstance(payload, dict):
            return {}

        details = payload.get("error", {})

        if not isinstance(details, dict):
            return {}

        return {
            "code": safe_error_identifier(details.get("code")),
            "type": safe_error_identifier(details.get("type")),
            "has_failed_generation": bool(
                details.get("failed_generation")
            ),
        }

    except (ValueError, TypeError, AttributeError, OSError):
        return {}

    finally:
        try:
            exc.close()
        except (OSError, AttributeError):
            pass


def parse_retry_after(headers) -> float | None:
    value = headers.get("Retry-After")

    if value is None:
        return None

    try:
        delay = float(value)

        if not math.isfinite(delay) or delay < 0:
            return None

        return delay

    except (ValueError, TypeError):
        return None


@dataclass
class GroqClient:
    transport: HttpTransport | None = None

    def complete(self, *, system: str, user: str, history=None) -> str:
        if not settings.GROQ_ENABLED or not settings.GROQ_API_KEY:
            raise AiUnavailableError(
                "AI provider is disabled or not configured."
            )

        model = settings.GROQ_MODEL
        max_attempts = settings.GROQ_MAX_RETRIES + 1
        timeout = settings.GROQ_TIMEOUT_SECONDS

        if (
            max_attempts < 1
            or timeout <= 0
            or settings.GROQ_MAX_OUTPUT_TOKENS < 1
        ):
            raise AiUnavailableError(
                "Invalid AI provider configuration."
            )

        messages = [{"role": "system", "content": system}]

        for item in history or []:
            if not isinstance(item, dict):
                continue

            role = item.get("role")
            content = item.get("content")

            if not isinstance(content, str) or not content.strip():
                continue

            if role in ("player", "user"):
                api_role = "user"
            elif role in ("npc", "assistant"):
                api_role = "assistant"
            else:
                continue

            messages.append({
                "role": api_role,
                "content": content,
            })

        messages.append({
            "role": "user",
            "content": user,
        })

        response_format = get_response_format(system, model)

        payload_data = {
            "model": model,
            "messages": messages,
            "max_completion_tokens": settings.GROQ_MAX_OUTPUT_TOKENS,
            "temperature": 0.2,
            "response_format": response_format,
        }

        if model in GPT_OSS_MODELS:
            payload_data["reasoning_effort"] = "low"

        payload = json.dumps(
            payload_data,
            ensure_ascii=False,
        ).encode("utf-8")

        headers = {
            "Authorization": f"Bearer {settings.GROQ_API_KEY}",
            "Content-Type": "application/json",
            "User-Agent": "FreelanceEmpire/1.0",
            "Accept": "application/json",
        }

        transport = self.transport or UrllibTransport()
        last_error = None

        for attempt in range(max_attempts):
            delay = min(MAX_RETRY_DELAY, 0.5 * (2 ** attempt))

            try:
                raw = transport.send(payload, headers, timeout)
                response = json.loads(raw)

                choice = response["choices"][0]

                if choice.get("finish_reason") == "length":
                    raise ValueError("AI response was truncated.")

                message = choice["message"]

                if message.get("refusal"):
                    raise AiUnavailableError(
                        "AI provider refused the request."
                    )

                content = message.get("content")

                if not isinstance(content, str) or not content.strip():
                    raise ValueError("Missing AI response content.")

                content = content.strip()

                if response_format["type"] == "json_schema":
                    parsed = json.loads(content)

                    if not isinstance(parsed, dict):
                        raise ValueError(
                            "AI response is not a JSON object."
                        )

                logger.debug(
                    "Groq request successful | Attempt: %s/%s | Model: %s",
                    attempt + 1,
                    max_attempts,
                    model,
                )

                return content

            except error.HTTPError as exc:
                last_error = exc
                response_headers = exc.headers or {}

                retry_after = parse_retry_after(response_headers)
                details = read_error_details(exc)

                error_code = details.get("code", "unknown")
                error_type = details.get("type", "unknown")

                logger.warning(
                    "Groq HTTP error: %s | Code: %s | Type: %s | "
                    "Attempt: %s/%s | Retry-After: %s | "
                    "Remaining requests: %s | Remaining tokens: %s | "
                    "Requests reset: %s | Tokens reset: %s",
                    exc.code,
                    error_code,
                    error_type,
                    attempt + 1,
                    max_attempts,
                    response_headers.get("Retry-After", "unknown"),
                    response_headers.get(
                        "x-ratelimit-remaining-requests", "unknown"
                    ),
                    response_headers.get(
                        "x-ratelimit-remaining-tokens", "unknown"
                    ),
                    response_headers.get(
                        "x-ratelimit-reset-requests", "unknown"
                    ),
                    response_headers.get(
                        "x-ratelimit-reset-tokens", "unknown"
                    ),
                )

                generation_failure = (
                    exc.code == 400
                    and (
                        error_code in RETRYABLE_GENERATION_CODES
                        or details.get("has_failed_generation", False)
                    )
                )

                retryable = (
                    exc.code in RETRYABLE_HTTP_CODES
                    or generation_failure
                )

                if not retryable:
                    raise AiUnavailableError(
                        f"AI provider rejected the request "
                        f"(HTTP {exc.code}, code: {error_code})."
                    ) from exc

                if retry_after is not None:
                    if retry_after > MAX_RETRY_DELAY:
                        logger.warning(
                            "Groq retry delay %.2fs exceeds permitted delay.",
                            retry_after,
                        )

                        raise AiUnavailableError(
                            "AI provider temporarily rate limited."
                        ) from exc

                    delay = max(delay, retry_after)

                elif exc.code == 429:
                    raise AiUnavailableError(
                        "AI provider temporarily rate limited."
                    ) from exc

            except (
                error.URLError,
                TimeoutError,
                OSError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
            ) as exc:
                last_error = exc

                logger.warning(
                    "Groq request failed (%s) | Attempt: %s/%s",
                    type(exc).__name__,
                    attempt + 1,
                    max_attempts,
                )

            if attempt + 1 < max_attempts:
                logger.info("Retrying Groq request in %.2fs.", delay)
                time.sleep(delay)

        logger.warning(
            "Groq unavailable after %s attempts.",
            max_attempts,
        )

        raise AiUnavailableError(
            "AI provider is unavailable."
        ) from last_error
