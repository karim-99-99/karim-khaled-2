from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.invoices import mark_installment_paid, refresh_overdue_freezes
from billing.models import InstallmentInvoice
from billing.trial import activate_free_trial


@override_settings(
    GOLD_INSTALLMENT_2_DUE="2027-03-01",
    GOLD_INSTALLMENT_3_DUE="2027-04-01",
    PLAN_PRICE_GOLD_INSTALLMENT="330",
    STRIPE_SECRET_KEY="",
    STUDENT_PAYMENTS_ENABLED=True,
)
class InstallmentPathTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-inst@test.local",
            password="Passw0rd!",
            full_name="أدمن",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.student = User.objects.create_user(
            email="student-inst@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
            is_active=False,
        )

    def test_trial_creates_three_scheduled_rows(self):
        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        rows = list(profile.installments.order_by("number"))
        self.assertEqual(len(rows), 3)
        self.assertEqual([r.number for r in rows], [1, 2, 3])
        self.assertEqual(rows[0].amount, Decimal("330.00"))
        self.assertEqual(rows[1].due_date.isoformat(), "2027-03-01")
        self.assertEqual(rows[2].due_date.isoformat(), "2027-04-01")
        self.assertEqual(rows[0].status, InstallmentInvoice.Status.SCHEDULED)

    def test_mark_installment_1_paid_extends_access(self):
        profile, sub = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        row = profile.installments.get(number=1)
        mark_installment_paid(row, reference="TEST-INV-1")
        profile.refresh_from_db()
        sub.refresh_from_db()
        self.assertTrue(profile.installment_1_paid_at)
        self.assertEqual(row.status, InstallmentInvoice.Status.PAID)
        self.assertGreaterEqual(sub.days_remaining, 30)

    def test_overdue_installment_2_freezes_unlocks(self):
        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        row2 = profile.installments.get(number=2)
        row2.due_date = timezone.localdate() - timedelta(days=1)
        row2.save(update_fields=["due_date"])
        refresh_overdue_freezes(profile_id=profile.id)
        profile.refresh_from_db()
        self.assertTrue(profile.content_unlock_frozen)
        self.assertIsNotNone(profile.content_unlock_frozen_at)

        mark_installment_paid(row2, reference="TEST-INV-2")
        profile.refresh_from_db()
        self.assertFalse(profile.content_unlock_frozen)

    def test_open_installment_without_stripe_keys(self):
        activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/installments/open/",
            {"number": 1},
            format="json",
        )
        self.assertEqual(res.status_code, 200, res.data)
        self.assertIn("billing", res.data)
        self.assertEqual(len(res.data["billing"]["installments"]), 3)

    @override_settings(STUDENT_PAYMENTS_ENABLED=False)
    def test_open_installment_blocked_when_payments_disabled(self):
        activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        self.client.force_authenticate(user=self.student)
        res = self.client.post(
            "/api/subscription/installments/open/",
            {"number": 1},
            format="json",
        )
        self.assertEqual(res.status_code, 503, res.data)
        self.assertEqual(res.data["code"], "payments_coming_soon")

    def test_webhook_invoice_paid(self):
        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        row = profile.installments.get(number=1)
        # Without stripe key webhook returns 503
        res = self.client.post(
            "/api/stripe/webhook/",
            {
                "type": "invoice.paid",
                "data": {
                    "object": {
                        "id": "in_test",
                        "metadata": {"maram_installment_id": str(row.id)},
                    }
                },
            },
            format="json",
        )
        self.assertEqual(res.status_code, 503)
