from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from common.integrations import get_company_model

from .models import Loan, LoanStatus, PaymentStatus
from .services import (
    issue_loan,
    process_loan_payments_for_day,
)

User = get_user_model()
Company = get_company_model()


class BankingModuleTests(APITestCase):
    def setUp(self):
        self.user1 = User.objects.create_user(
            username="bank_player1",
            email="bank_player1@example.com",
            password="Password123!",
        )
        self.user2 = User.objects.create_user(
            username="bank_player2",
            email="bank_player2@example.com",
            password="Password123!",
        )
        self.company1 = Company.objects.create(
            owner=self.user1,
            name="Alpha Dev",
            balance=Decimal("90000.00"),
            reputation=55,
            level=3,
            completed_contracts=14,
        )
        self.company2 = Company.objects.create(
            owner=self.user2,
            name="Beta Dev",
            balance=Decimal("50000.00"),
            reputation=40,
            level=2,
            completed_contracts=6,
        )

    def test_issue_loan_and_schedule_creation(self):
        self.client.force_authenticate(user=self.user1)

        resp = self.client.post(
            "/api/banking/loans/apply/",
            {"amount": "15000.00", "term_days": 5, "current_game_day": 1},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        self.company1.refresh_from_db()
        self.assertEqual(self.company1.balance, Decimal("105000.00"))

        loan = Loan.objects.get(pk=resp.data["id"])
        self.assertEqual(loan.payments.count(), 5)
        self.assertEqual(
            sum(p.amount for p in loan.payments.all()),
            loan.total_payable,
        )

    def test_scheduled_and_early_loan_repayment(self):
        loan = issue_loan(
            self.company1, amount=Decimal("10000.00"), term_days=4, current_game_day=1
        )

        report = process_loan_payments_for_day(game_day=2)
        self.assertEqual(report["paid_count"], 1)

        loan.refresh_from_db()
        self.assertEqual(loan.payments.filter(status=PaymentStatus.PAID).count(), 1)
        self.assertLess(loan.remaining_balance, loan.total_payable)

        self.client.force_authenticate(user=self.user1)
        repay_resp = self.client.post(
            f"/api/banking/loans/{loan.id}/repay/",
            {"current_game_day": 2},
            format="json",
        )
        self.assertEqual(repay_resp.status_code, status.HTTP_200_OK)

        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanStatus.PAID_OFF)
        self.assertEqual(loan.remaining_balance, Decimal("0.00"))

    def test_loan_rejection_conditions(self):
        self.client.force_authenticate(user=self.user1)

        over_limit = self.client.post(
            "/api/banking/loans/apply/",
            {"amount": "5000000.00", "term_days": 5, "current_game_day": 1},
            format="json",
        )
        self.assertEqual(over_limit.status_code, status.HTTP_400_BAD_REQUEST)

        issue_loan(
            self.company1, amount=Decimal("5000.00"), term_days=4, current_game_day=1
        )
        issue_loan(
            self.company1, amount=Decimal("5000.00"), term_days=4, current_game_day=1
        )

        third_loan = self.client.post(
            "/api/banking/loans/apply/",
            {"amount": "5000.00", "term_days": 4, "current_game_day": 1},
            format="json",
        )
        self.assertEqual(third_loan.status_code, status.HTTP_400_BAD_REQUEST)

    def test_overdue_payment_and_penalty(self):
        loan = issue_loan(
            self.company1, amount=Decimal("10000.00"), term_days=3, current_game_day=1
        )
        self.company1.balance = Decimal("0.00")
        self.company1.save(update_fields=["balance"])

        report = process_loan_payments_for_day(game_day=2)
        self.assertEqual(report["overdue_count"], 1)

        loan.refresh_from_db()
        self.assertEqual(loan.status, LoanStatus.OVERDUE)
        self.assertEqual(loan.overdue_days_count, 1)

        first_payment = loan.payments.get(installment_number=1)
        self.assertEqual(first_payment.status, PaymentStatus.OVERDUE)
        self.assertGreater(first_payment.penalty_amount, Decimal("0.00"))

    def test_prevent_double_charge_same_day(self):
        issue_loan(
            self.company1, amount=Decimal("10000.00"), term_days=4, current_game_day=1
        )
        self.company1.refresh_from_db()
        balance_before = self.company1.balance

        first_run = process_loan_payments_for_day(game_day=2)
        self.company1.refresh_from_db()
        balance_after_first = self.company1.balance

        second_run = process_loan_payments_for_day(game_day=2)
        self.company1.refresh_from_db()
        balance_after_second = self.company1.balance

        self.assertEqual(first_run["paid_count"], 1)
        self.assertEqual(second_run["paid_count"], 0)
        self.assertLess(balance_after_first, balance_before)
        self.assertEqual(balance_after_first, balance_after_second)

    def test_cannot_access_or_repay_other_player_loan(self):
        loan_user1 = issue_loan(
            self.company1, amount=Decimal("8000.00"), term_days=3, current_game_day=1
        )

        self.client.force_authenticate(user=self.user2)
        get_resp = self.client.get(f"/api/banking/loans/{loan_user1.id}/")
        self.assertEqual(get_resp.status_code, status.HTTP_404_NOT_FOUND)

        repay_resp = self.client.post(
            f"/api/banking/loans/{loan_user1.id}/repay/",
            {"current_game_day": 1},
            format="json",
        )
        self.assertEqual(repay_resp.status_code, status.HTTP_404_NOT_FOUND)
