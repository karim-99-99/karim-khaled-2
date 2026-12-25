from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import Payment


@override_settings(
    SUBSCRIPTION_CURRENCY="SAR",
    SUBSCRIPTION_PRICES={"silver": "190", "gold": "990"},
    SUBSCRIPTION_DAYS={"silver": 365, "gold": 365},
    PLAN_PRICE_GOLD_INSTALLMENT="330",
    GOLD_INSTALLMENT_2_DUE="2027-03-01",
    GOLD_INSTALLMENT_3_DUE="2027-04-01",
    STRIPE_SECRET_KEY="",
)
class SubscriptionPricingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.student = User.objects.create_user(
            email="student-pricing@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
        )

    def test_plans_are_public_and_priced(self):
        res = self.client.get("/api/subscription/plans/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["currency"], "SAR")
        self.assertFalse(res.data["auto_renew"])
        by_id = {p["id"]: p for p in res.data["plans"]}
        self.assertEqual(set(by_id), {"silver", "gold"})
        self.assertEqual(by_id["silver"]["price"], "190.00")
        self.assertEqual(by_id["gold"]["price"], "990.00")
        self.assertEqual(by_id["gold"]["days"], 365)
        self.assertEqual(by_id["gold"]["currency"], "SAR")
        self.assertFalse(by_id["gold"]["auto_renew"])
        self.assertTrue(by_id["gold"]["live_classes"])
        self.assertFalse(by_id["silver"]["live_classes"])
        self.assertEqual(by_id["gold"]["installment_amount"], "330.00")
        self.assertEqual(by_id["gold"]["installment_count"], 3)
        self.assertEqual(by_id["gold"]["installment_2_due"], "2027-03-01")
        self.assertEqual(by_id["gold"]["installment_3_due"], "2027-04-01")
        self.assertEqual(res.data["gold_billing"]["installment_amount"], "330.00")
        self.assertFalse(res.data["gold_billing"]["stripe_configured"])

    def test_sar_minor_units_for_stripe(self):
        from billing.stripe_catalog import sar_to_minor_units

        self.assertEqual(sar_to_minor_units("330"), 33000)
        self.assertEqual(sar_to_minor_units("990"), 99000)

    def test_checkout_is_disabled_by_default(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/checkout/",
            {"plan": "silver", "method": "card"},
            format="json",
        )
        self.assertEqual(res.status_code, 503, res.data)
        self.assertEqual(res.data["code"], "payments_coming_soon")
        self.assertIn("قريباً", res.data["detail"])
        self.assertFalse(Payment.objects.filter(student=self.student).exists())

    def test_plans_expose_payments_disabled_flag(self):
        res = self.client.get("/api/subscription/plans/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertFalse(res.data["payments_enabled"])
        self.assertEqual(res.data["payment_methods"], ["apple_pay", "card"])
        self.assertIn("قريباً", res.data["payments_message"])

    @override_settings(STUDENT_PAYMENTS_ENABLED=True)
    def test_checkout_records_the_listed_price(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/checkout/",
            {"plan": "silver", "method": "card"},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        payment = Payment.objects.get(student=self.student)
        self.assertEqual(payment.amount, Decimal("190.00"))
        self.assertEqual(payment.plan, "silver")
        self.assertEqual(payment.status, Payment.Status.SUCCESS)
        self.assertEqual(res.data["purchase"]["transaction_id"], str(payment.id))
        self.assertEqual(res.data["purchase"]["value"], 190.0)
        self.assertEqual(res.data["purchase"]["currency"], "SAR")
        self.assertEqual(res.data["purchase"]["plan_name"], "الباقة الفضية")

        mine = self.client.get("/api/subscription/")
        self.assertEqual(mine.status_code, 200, mine.data)
        ids = [row["transaction_id"] for row in mine.data["successful_payments"]]
        self.assertIn(str(payment.id), ids)

    @override_settings(STUDENT_PAYMENTS_ENABLED=True)
    def test_checkout_accepts_apple_pay(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/checkout/",
            {"plan": "silver", "method": "apple_pay"},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        payment = Payment.objects.get(student=self.student)
        self.assertEqual(payment.method, Payment.Method.CARD)
        self.assertEqual(res.data["purchase"]["currency"], "SAR")
        self.assertEqual(res.data["purchase"]["plan_name"], "الباقة الفضية")

        mine = self.client.get("/api/subscription/")
        self.assertEqual(mine.status_code, 200, mine.data)
        ids = [row["transaction_id"] for row in mine.data["successful_payments"]]
        self.assertIn(str(payment.id), ids)

    @override_settings(STUDENT_PAYMENTS_ENABLED=True)
    def test_wallet_method_rejected(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/checkout/",
            {"plan": "silver", "method": "wallet"},
            format="json",
        )
        self.assertEqual(res.status_code, 400, res.data)
        self.assertFalse(Payment.objects.filter(student=self.student).exists())

    @override_settings(STUDENT_PAYMENTS_ENABLED=True)
    def test_unknown_plan_is_rejected(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/checkout/", {"plan": "yearly"}, format="json"
        )
        self.assertEqual(res.status_code, 400)
