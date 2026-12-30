from datetime import timedelta
from decimal import Decimal

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from types import SimpleNamespace
from unittest.mock import patch

from billing.invoices import mark_installment_paid, open_installment_invoice, refresh_overdue_freezes
from billing.models import InstallmentInvoice
from billing.stripe_catalog import create_invoice_item_with_price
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


class _StripeObj(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc


class _FakeStripe:
    class Customer:
        @staticmethod
        def create(**kwargs):
            return _StripeObj(id="cus_test")

    class InvoiceItem:
        calls = []

        @classmethod
        def create(cls, **kwargs):
            cls.calls.append(kwargs)
            if "price" in kwargs:
                raise RuntimeError(
                    "Received unknown parameter: price. Did you mean pricing?"
                )
            return _StripeObj(id="ii_test")

    class Invoice:
        @staticmethod
        def create(**kwargs):
            return _StripeObj(id="in_test", status="draft", hosted_invoice_url="")

        @staticmethod
        def finalize_invoice(invoice_id):
            return _StripeObj(
                id=invoice_id,
                status="open",
                hosted_invoice_url="https://invoice.stripe.com/i/test",
            )

        @staticmethod
        def send_invoice(invoice_id):
            return _StripeObj(id=invoice_id)

        @staticmethod
        def retrieve(invoice_id):
            return _StripeObj(
                id=invoice_id,
                status="open",
                hosted_invoice_url="https://invoice.stripe.com/i/test",
            )


@override_settings(
    STRIPE_SECRET_KEY="sk_test_fake",
    STRIPE_PRICE_GOLD_INSTALLMENT="price_gold_installment",
    STUDENT_PAYMENTS_ENABLED=True,
)
class StripeInvoicePricingTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            email="admin-stripe@test.local",
            password="Passw0rd!",
            full_name="أدمن",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.student = User.objects.create_user(
            email="student-stripe@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
            is_active=True,
        )
        _FakeStripe.InvoiceItem.calls = []

    def test_invoice_item_uses_pricing_price(self):
        create_invoice_item_with_price(
            _FakeStripe,
            customer_id="cus_test",
            price_id="price_gold_installment",
            metadata={"maram_installment": "1"},
        )
        self.assertEqual(len(_FakeStripe.InvoiceItem.calls), 1)
        payload = _FakeStripe.InvoiceItem.calls[0]
        self.assertEqual(payload["pricing"], {"price": "price_gold_installment"})
        self.assertNotIn("price", payload)

    def test_open_installment_creates_hosted_invoice_with_pricing(self):
        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        row = profile.installments.get(number=1)
        with patch("billing.invoices.get_stripe_client", return_value=_FakeStripe):
            opened = open_installment_invoice(row, force=True)
        self.assertEqual(opened.status, InstallmentInvoice.Status.OPEN)
        self.assertEqual(
            opened.hosted_invoice_url, "https://invoice.stripe.com/i/test"
        )
        self.assertEqual(
            _FakeStripe.InvoiceItem.calls[0]["pricing"],
            {"price": "price_gold_installment"},
        )

    def test_paid_access_label_follows_next_installment(self):
        from billing.trial import billing_payload

        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        before = billing_payload(self.student)
        self.assertEqual(before["access_until_label"], "")
        self.assertFalse(before["show_installment_countdown"])

        mark_installment_paid(profile.installments.get(number=1), reference="TEST-INV-1")
        self.student.refresh_from_db()
        after_first = billing_payload(self.student)
        self.assertEqual(after_first["access_until"], "2027-03-01")
        self.assertEqual(after_first["access_until_label"], "1/3")
        self.assertFalse(after_first["show_installment_countdown"])

        row2 = profile.installments.get(number=2)
        row2.due_date = timezone.localdate() + timedelta(days=5)
        row2.save(update_fields=["due_date"])
        soon = billing_payload(self.student)
        self.assertTrue(soon["show_installment_countdown"])
        self.assertEqual(soon["days_until_next_installment"], 5)
        self.assertEqual(soon["access_until_label"], f"{row2.due_date.day}/{row2.due_date.month}")

        mark_installment_paid(row2, reference="TEST-INV-2")
        self.student.refresh_from_db()
        after_second = billing_payload(self.student)
        self.assertEqual(after_second["access_until"], "2027-04-01")
        self.assertEqual(after_second["access_until_label"], "1/4")
