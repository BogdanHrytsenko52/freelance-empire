import random
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from common.integrations import get_company_model
from competitors.services import seed_competitors

from .services import build_company_analytics

User = get_user_model()
Company = get_company_model()


class AnalyticsModuleTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="analytics_tester",
            email="analytics_tester@example.com",
            password="Password123!",
        )
        self.company = Company.objects.create(
            owner=self.user,
            name="Analytics Corp",
            balance=Decimal("120000.00"),
            reputation=65,
            level=4,
            completed_contracts=20,
        )

    def test_financial_calculations_and_benchmark(self):
        seed_competitors(count=20, rng=random.Random(15))

        data = build_company_analytics(
            company=self.company,
            forecast_days=10,
            period_income=Decimal("50000.00"),
            period_expenses=Decimal("20000.00"),
        )

        self.assertEqual(data["financial_summary"]["net_profit"], Decimal("30000.00"))
        self.assertEqual(
            data["financial_summary"]["profit_margin_percent"], Decimal("60.00")
        )
        self.assertEqual(data["forecast"]["forecast_days"], 10)
        self.assertEqual(data["stability"]["rating"], "stable")
        self.assertGreaterEqual(
            data["competitor_benchmark"]["market_rank_by_reputation"], 1
        )

    def test_analytics_endpoint_success(self):
        seed_competitors(count=20, rng=random.Random(16))
        self.client.force_authenticate(user=self.user)

        resp = self.client.get("/api/analytics/company/?forecast_days=14")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["forecast"]["forecast_days"], 14)
        self.assertIn("financial_summary", resp.data)
        self.assertIn("competitor_benchmark", resp.data)

    def test_critical_stability_on_negative_balance(self):
        self.company.balance = Decimal("-5000.00")
        self.company.save(update_fields=["balance"])

        data = build_company_analytics(company=self.company, forecast_days=5)
        self.assertEqual(data["stability"]["rating"], "critical")

    def test_invalid_forecast_days_rejected(self):
        self.client.force_authenticate(user=self.user)

        resp_zero = self.client.get("/api/analytics/company/?forecast_days=0")
        self.assertEqual(resp_zero.status_code, status.HTTP_400_BAD_REQUEST)

        resp_too_large = self.client.get("/api/analytics/company/?forecast_days=120")
        self.assertEqual(resp_too_large.status_code, status.HTTP_400_BAD_REQUEST)

        resp_non_int = self.client.get("/api/analytics/company/?forecast_days=abc")
        self.assertEqual(resp_non_int.status_code, status.HTTP_400_BAD_REQUEST)

    def test_analytics_fails_without_company_or_auth(self):
        unauth_resp = self.client.get("/api/analytics/company/")
        self.assertEqual(unauth_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        other_user = User.objects.create_user(
            username="no_company_analytics",
            email="no_company_analytics@example.com",
            password="Password123!",
        )
        self.client.force_authenticate(user=other_user)
        no_comp_resp = self.client.get("/api/analytics/company/")
        self.assertEqual(no_comp_resp.status_code, status.HTTP_404_NOT_FOUND)
