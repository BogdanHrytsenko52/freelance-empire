from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from companies.models import Company

User = get_user_model()


@pytest.fixture
def make_user(db):
    """Шаблон для створення тестових користувачів під кастомну модель accounts.User"""
    counter = {"n": 0}

    def _create_user(
        *,
        username: str | None = None,
        email: str | None = None,
        password: str = "TestPass123!",
    ):
        counter["n"] += 1
        idx = counter["n"]
        username_val = username or f"player_{idx}"
        email_val = email or f"player_{idx}@example.com"

        field_names = {f.name for f in User._meta.get_fields()}
        kwargs: dict[str, object] = {"password": password}
        if "username" in field_names:
            kwargs["username"] = username_val
        if "email" in field_names:
            kwargs["email"] = email_val

        return User.objects.create_user(**kwargs)

    return _create_user


@pytest.fixture
def user(make_user):
    return make_user(username="main_player", email="main@example.com")


@pytest.fixture
def other_user(make_user):
    return make_user(username="other_player", email="other@example.com")


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def auth_client(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


@pytest.fixture
def other_auth_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=other_user)
    return client


@pytest.fixture
def company(user) -> Company:
    return Company.objects.create(
        owner=user,
        name="Empire Studio",
        balance=Decimal("100000.00"),
        reputation=50,
        level=1,
    )


@pytest.fixture
def other_company(other_user) -> Company:
    return Company.objects.create(
        owner=other_user,
        name="Rival Agency",
        balance=Decimal("100000.00"),
        reputation=50,
        level=1,
    )

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def isolate_test_cache(settings):
    settings.CACHES = {
        **settings.CACHES,
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "freelance-empire-tests",
        },
    }
    cache.clear()
    yield
    cache.clear()
