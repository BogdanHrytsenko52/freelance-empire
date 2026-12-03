
"""Validated creative contract text with diverse local fallback."""

import json
import logging
from dataclasses import dataclass
from random import choice

from .groq_client import AiUnavailableError, GroqClient
from .prompts import CONTRACT_SYSTEM_PROMPT
from .validators import AiValidationError


logger = logging.getLogger(__name__)


CATEGORIES = (
    "Landing Page",
    "Corporate Website",
    "Online Store",
    "REST API",
    "Web Application",
    "Mobile Application",
    "Automation",
)


PERSONALITIES = (
    "demanding",
    "friendly",
    "frugal",
    "impatient",
    "pedantic",
    "flexible",
)


CLIENT_NAMES = (
    "Максим Бондаренко",
    "Анна Шевченко",
    "Дмитро Кравченко",
    "Ірина Мельник",
    "Олександр Ткаченко",
    "Вікторія Савченко",
    "Артем Лисенко",
    "Марія Коваль",
    "Денис Романенко",
    "Катерина Мороз",
    "Владислав Петренко",
    "Софія Поліщук",
    "Михайло Гончаренко",
    "Наталія Бойко",
    "Андрій Марченко",
)


COMPANY_NAMES = (
    "Vector Digital",
    "Nova Systems",
    "Atlas Solutions",
    "Urban Tech",
    "Pixel Forge",
    "Dynamo Studio",
    "Horizon Group",
    "Terra Digital",
    "Quantum Works",
    "Vertex Labs",
    "Orion Technologies",
    "SmartBridge",
    "Nexus Studio",
    "Astra Solutions",
    "Delta Systems",
)


CLIENT_STORIES = (
    "Компанія розвиває новий цифровий продукт.",
    "Клієнт планує модернізувати наявні бізнес-процеси.",
    "Підприємство шукає надійного технічного партнера.",
    "Компанія готується до запуску нового сервісу.",
    "Замовник хоче покращити якість цифрових послуг.",
    "Бізнес потребує сучасного та стабільного рішення.",
)


CATEGORY_DATA = {
    "Landing Page": (
        "Розробка посадкової сторінки",
        "Створення адаптивної сторінки для презентації послуг компанії.",
        (
            "Реалізувати адаптивний інтерфейс",
            "Перевірити коректність відображення сторінки",
        ),
    ),
    "Corporate Website": (
        "Корпоративний сайт",
        "Розробка інформаційного сайту для представлення компанії.",
        (
            "Реалізувати основні інформаційні сторінки",
            "Перевірити навігацію та адаптивність",
        ),
    ),
    "Online Store": (
        "Інтерфейс інтернет-магазину",
        "Створення зручного інтерфейсу каталогу товарів.",
        (
            "Реалізувати каталог та картки товарів",
            "Протестувати користувацький інтерфейс",
        ),
    ),
    "REST API": (
        "Розробка REST API",
        "Створення серверного API для роботи з бізнес-даними.",
        (
            "Реалізувати необхідні API-ендпоінти",
            "Перевірити коректність запитів та відповідей",
        ),
    ),
    "Web Application": (
        "Розробка вебзастосунку",
        "Створення користувацького інтерфейсу цифрового сервісу.",
        (
            "Реалізувати основні екрани застосунку",
            "Протестувати користувацькі сценарії",
        ),
    ),
    "Mobile Application": (
        "Інтерфейс мобільного застосунку",
        "Розробка інтерфейсу сервісу для мобільних пристроїв.",
        (
            "Реалізувати основні мобільні екрани",
            "Перевірити стабільність інтерфейсу",
        ),
    ),
    "Automation": (
        "Автоматизація бізнес-процесів",
        "Розробка програмного рішення для автоматизації рутинних операцій.",
        (
            "Реалізувати логіку автоматизації",
            "Перевірити коректність виконання операцій",
        ),
    ),
}


@dataclass(frozen=True)
class ContractText:
    title: str
    description: str
    client_story: str
    company_name: str
    client_name: str
    requirements: tuple[str, ...]
    npc_personality: str


def fallback_contract(category: str) -> ContractText:
    """Generate diverse contract text without an external provider."""

    if category not in CATEGORIES:
        raise AiValidationError("Unknown contract category.")

    title, description, requirements = CATEGORY_DATA[category]

    company = choice(COMPANY_NAMES)
    client = choice(CLIENT_NAMES)

    return ContractText(
        title=f"{title} — {company}",
        description=description,
        client_story=choice(CLIENT_STORIES),
        company_name=company,
        client_name=client,
        requirements=requirements,
        npc_personality=choice(PERSONALITIES),
    )


def parse_contract_text(
    raw: str,
    *,
    category: str,
) -> ContractText:

    if category not in CATEGORIES:
        raise AiValidationError("Unknown contract category.")

    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise AiValidationError(
            "Contract text is not JSON."
        ) from error

    expected = {
        "title",
        "description",
        "client_story",
        "company_name",
        "client_name",
        "requirements",
        "npc_personality",
    }

    if not isinstance(value, dict) or set(value) != expected:
        raise AiValidationError(
            "Contract text schema is invalid."
        )

    if value["npc_personality"] not in PERSONALITIES:
        raise AiValidationError(
            "Invalid NPC personality."
        )

    requirements = value["requirements"]

    if (
        not isinstance(requirements, list)
        or not 1 <= len(requirements) <= 8
    ):
        raise AiValidationError(
            "Requirements must be a list of 1 to 8 strings."
        )

    texts = [
        value[key]
        for key in expected
        if key not in ("requirements", "npc_personality")
    ]

    if any(
        not isinstance(text, str)
        or not text.strip()
        or len(text) > 1000
        for text in texts
    ):
        raise AiValidationError(
            "Contract contains invalid text fields."
        )

    if any(
        not isinstance(item, str)
        or not item.strip()
        or len(item) > 300
        for item in requirements
    ):
        raise AiValidationError(
            "Contract contains invalid requirements."
        )

    return ContractText(
        title=value["title"].strip(),
        description=value["description"].strip(),
        client_story=value["client_story"].strip(),
        company_name=value["company_name"].strip(),
        client_name=value["client_name"].strip(),
        requirements=tuple(
            item.strip() for item in requirements
        ),
        npc_personality=value["npc_personality"],
    )


class ContractTextGenerator:

    def __init__(self, client: GroqClient):
        self.client = client

    def generate(
        self,
        *,
        category: str,
        parameters=None,
    ) -> ContractText:

        if category not in CATEGORIES:
            raise AiValidationError(
                "Unknown contract category."
            )

        try:
            raw = self.client.complete(
                system=CONTRACT_SYSTEM_PROMPT,
                user=(
                    f"Category: {category}\n"
                    "Server-owned scope: "
                    + json.dumps(
                        parameters or {},
                        ensure_ascii=False,
                    )
                ),
            )

            result = parse_contract_text(
                raw,
                category=category,
            )

            logger.info(
                "AI contract generated successfully: %s",
                category,
            )

            return result

        except AiUnavailableError as error:
            logger.warning(
                "Contract provider unavailable: %s. "
                "Using local fallback.",
                error,
            )

        except AiValidationError as error:
            logger.warning(
                "Contract validation failed: %s. "
                "Using local fallback.",
                error,
            )

        return fallback_contract(category)
