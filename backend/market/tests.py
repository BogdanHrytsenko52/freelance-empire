import random
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from common.integrations import get_company_model
from competitors.models import CompetitorSpecialization
from competitors.services import seed_competitors

from .models import MarketSnapshot
from .services import calculate_competitiveness, update_market_for_day

User = get_user_model()
Company = get_company_model()


class MarketModuleTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="market_tester", password="Password123!"
        )
        self.company = Company.objects.create(
            owner=self.user,
            name="Market Test Studio",
            balance=Decimal("70000.00"),
            reputation=60,
            level=4,
            completed_contracts=15,
        )

    def test_market_state_updates_and_history_saved(self):
        snap1 = update_market_for_day(game_day=1, rng=random.Random(11))
        snap2 = update_market_for_day(game_day=2, rng=random.Random(22))

        self.assertEqual(MarketSnapshot.objects.count(), 2)
        self.assertIn(CompetitorSpecialization.WEB_DEV, snap1.category_demand)
        self.assertEqual(snap2.game_day, 2)

        self.client.force_authenticate(user=self.user)
        current_resp = self.client.get("/api/market/current/")
        self.assertEqual(current_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(current_resp.data["game_day"], 2)

        history_resp = self.client.get("/api/market/history/")
        self.assertEqual(history_resp.status_code, status.HTTP_200_OK)

    def test_competitiveness_specialization_bonus(self):
        snap = update_market_for_day(game_day=1, rng=random.Random(5))

        matching_score = calculate_competitiveness(
            reputation=50,
            level=3,
            company_specialization=CompetitorSpecialization.DATA_AI,
            contract_category=CompetitorSpecialization.DATA_AI,
            snapshot=snap,
        )
        non_matching_score = calculate_competitiveness(
            reputation=50,
            level=3,
            company_specialization=CompetitorSpecialization.DESIGN,
            contract_category=CompetitorSpecialization.DATA_AI,
            snapshot=snap,
        )
        self.assertGreater(matching_score, non_matching_score)

    def test_market_competition_endpoint_success(self):
        seed_competitors(count=20, rng=random.Random(3))
        self.client.force_authenticate(user=self.user)

        resp = self.client.post(
            "/api/market/competition/",
            {"contract_category": CompetitorSpecialization.WEB_DEV, "game_day": 1},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("player_competitiveness", resp.data)
        self.assertIn("estimated_win_probability_percent", resp.data)
        self.assertLessEqual(len(resp.data["top_rivals"]), 5)

    def test_market_snapshot_not_duplicated_for_same_day(self):
        first = update_market_for_day(game_day=4, rng=random.Random(99))
        second = update_market_for_day(game_day=4, rng=random.Random(100))

        self.assertEqual(first.id, second.id)
        self.assertEqual(first.demand_index, second.demand_index)
        self.assertEqual(MarketSnapshot.objects.filter(game_day=4).count(), 1)

    def test_competition_invalid_category_rejected(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.post(
            "/api/market/competition/",
            {"contract_category": "unknown_category", "game_day": 1},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_competition_fails_when_user_has_no_company(self):
        user_without_company = User.objects.create_user(
            username="no_comp_user",
            email="no_comp_user@example.com",
            password="Password123!",
        )
        self.client.force_authenticate(user=user_without_company)

        resp = self.client.post(
            "/api/market/competition/",
            {"contract_category": CompetitorSpecialization.WEB_DEV, "game_day": 1},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)
