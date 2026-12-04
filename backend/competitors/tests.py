import random
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from .models import CompetitorCompany, CompetitorDayLog
from .services import process_competitors_game_day, seed_competitors

User = get_user_model()


class CompetitorsModuleTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="npc_tester",
            email="npc_tester@example.com",
            password="Password123!",
        )
        self.admin = User.objects.create_user(
            username="npc_admin",
            email="npc_admin@example.com",
            password="Password123!",
            role="admin",
        )

    def test_seed_competitors_success(self):
        created = seed_competitors(count=25, rng=random.Random(42))
        self.assertEqual(len(created), 25)
        self.assertEqual(CompetitorCompany.objects.count(), 25)

    def test_competitors_game_day_development(self):
        created = seed_competitors(count=20, rng=random.Random(10))
        initial_state = {
            c.id: (c.balance, c.reputation, c.completed_contracts) for c in created
        }

        report = process_competitors_game_day(
            game_day=1,
            demand_multiplier=Decimal("1.25"),
            rng=random.Random(10),
        )
        self.assertFalse(report["already_processed"])
        self.assertEqual(report["processed_companies"], 20)
        self.assertTrue(CompetitorDayLog.objects.filter(game_day=1).exists())

        updated_state = {
            c.id: (c.balance, c.reputation, c.completed_contracts)
            for c in CompetitorCompany.objects.all()
        }
        self.assertNotEqual(initial_state, updated_state)

    def test_seed_endpoint_fails_if_already_seeded(self):
        seed_competitors(count=20, rng=random.Random(1))
        self.client.force_authenticate(user=self.admin)

        resp = self.client.post("/api/competitors/seed/")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_seed_competitors_invalid_count(self):
        with self.assertRaises(ValueError):
            seed_competitors(count=15)

        with self.assertRaises(ValueError):
            seed_competitors(count=35)

    def test_competitors_api_list_and_seed(self):
        self.client.force_authenticate(user=self.admin)

        seed_resp = self.client.post("/api/competitors/seed/")
        self.assertEqual(seed_resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(seed_resp.data["created_count"], 25)

        self.client.force_authenticate(user=self.user)
        list_resp = self.client.get("/api/competitors/")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)

    def test_prevent_duplicate_game_day_processing(self):
        seed_competitors(count=20, rng=random.Random(7))

        first = process_competitors_game_day(game_day=3, rng=random.Random(7))
        balances_after_first = {
            c.id: c.balance for c in CompetitorCompany.objects.all()
        }

        second = process_competitors_game_day(game_day=3, rng=random.Random(7))
        balances_after_second = {
            c.id: c.balance for c in CompetitorCompany.objects.all()
        }

        self.assertFalse(first["already_processed"])
        self.assertTrue(second["already_processed"])
        self.assertEqual(balances_after_first, balances_after_second)

    def test_unauthenticated_access_denied(self):
        resp = self.client.get("/api/competitors/")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
