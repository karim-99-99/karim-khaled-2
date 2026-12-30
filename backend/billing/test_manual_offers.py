from decimal import Decimal

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import InstallmentInvoice, ManualBillingOffer, Payment, StudentBillingProfile
from billing.manual_offers import create_full_cash_for_student, mark_manual_offer_paid


@override_settings(
    SUBSCRIPTION_CURRENCY="SAR",
    SUBSCRIPTION_PRICES={"silver": "190", "gold": "990"},
    SUBSCRIPTION_DAYS={"silver": 365, "gold": 365},
    PLAN_PRICE_GOLD_INSTALLMENT="330",
    GOLD_INSTALLMENT_2_DUE="2027-03-01",
    GOLD_INSTALLMENT_3_DUE="2027-04-01",
    STRIPE_SECRET_KEY="",
    STUDENT_PAYMENTS_ENABLED=True,
)
class ManualBillingPathsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-manual@test.local",
            password="Passw0rd!",
            full_name="أدمن",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.student = User.objects.create_user(
            email="student-manual@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
            is_active=True,
        )

    def test_path_b_full_cash_checkout_and_mark_paid(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/checkout/",
            {"plan": "gold", "method": "card", "pay_mode": "full"},
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["status"], "full_cash_offer")
        offer = ManualBillingOffer.objects.get(student=self.student)
        self.assertEqual(offer.kind, ManualBillingOffer.Kind.FULL_CASH)
        self.assertEqual(offer.amount, Decimal("990.00"))
        self.assertEqual(offer.status, ManualBillingOffer.Status.OPEN)

        mark_manual_offer_paid(offer, reference="CASH-TEST", actor=self.admin)
        offer.refresh_from_db()
        self.assertEqual(offer.status, ManualBillingOffer.Status.PAID)
        self.assertTrue(
            Payment.objects.filter(student=self.student, gateway_reference="CASH-TEST").exists()
        )
        profile = StudentBillingProfile.objects.get(student=self.student)
        self.assertTrue(profile.installment_1_paid_at)
        self.assertTrue(profile.installment_2_paid_at)
        self.assertTrue(profile.installment_3_paid_at)

        from billing.trial import billing_payload

        summary = billing_payload(self.student)["payment_summary"]
        self.assertTrue(summary["paid"])
        self.assertEqual(summary["kind"], "full")
        self.assertEqual(summary["label"], "سداد كامل")

        self.client.force_authenticate(user=self.admin)
        payments = self.client.get("/api/admin/payments/")
        self.assertEqual(payments.status_code, 200, payments.data)
        paid_rows = [
            p
            for p in (payments.data.get("results") or payments.data)
            if p["student"] == self.student.id and p["gateway_reference"] == "CASH-TEST"
        ]
        self.assertEqual(paid_rows[0]["payment_label"], "سداد كامل")
        self.assertEqual(paid_rows[0]["amount"], "990.00")

    def test_path_c_custom_installments(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/admin/users/{self.student.id}/billing/custom-installments/",
            {
                "due1": "2027-02-10",
                "due2": "2027-03-15",
                "due3": "2027-04-20",
                "amount1": "300",
                "amount2": "330",
                "amount3": "360",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        profile = StudentBillingProfile.objects.get(student=self.student)
        self.assertEqual(profile.billing_mode, StudentBillingProfile.BillingMode.MANUAL)
        self.assertEqual(profile.exception_kind, StudentBillingProfile.ExceptionKind.CUSTOM_DATES)
        rows = list(InstallmentInvoice.objects.filter(profile=profile).order_by("number"))
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0].due_date.isoformat(), "2027-02-10")
        self.assertEqual(rows[0].amount, Decimal("300.00"))
        self.assertEqual(rows[2].amount, Decimal("360.00"))
        self.assertEqual(len(res.data["billing"]["installments"]), 3)

    def test_paths_d_g_admin_offer_and_student_open(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/admin/users/{self.student.id}/billing/offers/",
            {
                "kind": "one_class",
                "amount": "55",
                "title": "حصة أحياء",
                "open_now": True,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        offer_id = res.data["offer_id"]
        offer = ManualBillingOffer.objects.get(id=offer_id)
        self.assertEqual(offer.status, ManualBillingOffer.Status.OPEN)
        self.assertEqual(offer.amount, Decimal("55.00"))

        self.client.force_authenticate(user=self.student)
        open_res = self.client.post(
            "/api/subscription/offers/open/",
            {"offer_id": offer_id},
            format="json",
        )
        self.assertEqual(open_res.status_code, 200, open_res.data)
        self.assertTrue(
            any(o["id"] == offer_id for o in open_res.data["billing"]["offers"])
        )

        self.client.force_authenticate(user=self.admin)
        paid = self.client.post(
            f"/api/admin/users/{self.student.id}/billing/offers/{offer_id}/mark-paid/",
            {},
            format="json",
        )
        self.assertEqual(paid.status_code, 200, paid.data)
        offer.refresh_from_db()
        self.assertEqual(offer.status, ManualBillingOffer.Status.PAID)

    def test_webhook_helper_marks_offer_paid(self):
        from billing.manual_offers import handle_stripe_offer_paid

        offer = create_full_cash_for_student(student=self.student, actor=self.admin)
        handled = handle_stripe_offer_paid(
            {
                "id": "in_offer_test",
                "metadata": {"maram_offer_id": str(offer.id)},
                "hosted_invoice_url": "https://example.com/inv",
            }
        )
        self.assertIsNotNone(handled)
        offer.refresh_from_db()
        self.assertEqual(offer.status, ManualBillingOffer.Status.PAID)
        self.assertEqual(offer.stripe_invoice_id, "in_offer_test")
