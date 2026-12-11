from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import Payment, StudentBillingProfile, Subscription
from billing.trial import activate_free_trial, billing_payload, request_free_trial


@override_settings(
    GOLD_INSTALLMENT_2_DUE="2027-03-01",
    GOLD_INSTALLMENT_3_DUE="2027-04-01",
)
class FreeTrialActivationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.admin = User.objects.create_user(
            email="admin-trial@test.local",
            password="Passw0rd!",
            full_name="أدمن",
            role=User.Role.ADMIN,
            is_staff=True,
        )
        self.student = User.objects.create_user(
            email="student-trial@test.local",
            password="Passw0rd!",
            full_name="طالب",
            role=User.Role.STUDENT,
            is_active=True,
        )

    def test_student_can_request_free_trial(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post("/api/subscription/trial/request/", {}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["status"], "trial_requested")
        self.assertTrue(res.data["billing"]["trial_requested"])
        self.assertFalse(res.data["billing"]["can_request_trial"])
        self.assertFalse(res.data["billing"]["trial_active"])
        # Idempotent second press.
        res2 = self.client.post("/api/subscription/trial/request/", {}, format="json")
        self.assertEqual(res2.status_code, 201, res2.data)
        self.assertTrue(
            StudentBillingProfile.objects.filter(
                student=self.student, trial_requested_at__isnull=False
            ).exists()
        )

    def test_admin_activate_with_explicit_dates(self):
        request_free_trial(student=self.student, actor=self.student)
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/admin/users/{self.student.id}/activate-trial/",
            {
                "start_date": "2026-12-11",
                "end_date": "2026-12-17",
                "has_admin_notes": False,
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["billing"]["trial_days"], 7)
        self.assertFalse(res.data["billing"]["trial_requested"])
        profile = StudentBillingProfile.objects.get(student=self.student)
        self.assertEqual(profile.trial_days, 7)
        self.assertIsNotNone(profile.trial_started_at)
        self.assertIsNotNone(profile.trial_ends_at)

    def test_cohort_auto_sets_march_april_dues(self):
        profile, sub = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        self.student.refresh_from_db()
        self.assertTrue(self.student.is_active)
        self.assertEqual(profile.billing_mode, StudentBillingProfile.BillingMode.COHORT_AUTO)
        self.assertEqual(profile.installment_2_due.isoformat(), "2027-03-01")
        self.assertEqual(profile.installment_3_due.isoformat(), "2027-04-01")
        self.assertEqual(sub.plan, Subscription.Plan.GOLD)
        self.assertTrue(
            Payment.objects.filter(
                student=self.student, gateway_reference="ADMIN-TRIAL"
            ).exists()
        )
        payload = billing_payload(self.student)
        self.assertTrue(payload["exists"])
        self.assertTrue(payload["trial_active"])
        self.assertFalse(payload["needs_first_payment"])

    def test_manual_requires_exception_kind(self):
        with self.assertRaises(ValueError):
            activate_free_trial(
                student=self.student,
                actor=self.admin,
                days=10,
                has_admin_notes=True,
                exception_kind="",
            )

    def test_admin_api_activate_trial(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.post(
            f"/api/admin/users/{self.student.id}/activate-trial/",
            {
                "days": 10,
                "has_admin_notes": True,
                "exception_kind": "one_subject",
                "admin_notes": "مادة أحياء فقط",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["status"], "trial_activated")
        self.assertEqual(res.data["billing"]["billing_mode"], "manual")
        self.assertEqual(res.data["billing"]["exception_kind"], "one_subject")
        self.assertIsNone(res.data["billing"]["installment_2_due"])

    def test_pay_reminder_near_trial_end(self):
        profile, _ = activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        profile.trial_ends_at = timezone.now() + timedelta(hours=12)
        profile.save(update_fields=["trial_ends_at"])
        payload = billing_payload(self.student)
        self.assertTrue(payload["needs_first_payment"])
