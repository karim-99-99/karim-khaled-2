from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from billing.models import Payment, StudentBillingProfile, Subscription
from billing.trial import (
    activate_free_trial,
    billing_payload,
    cancel_free_trial,
    ensure_signup_free_trial,
    request_free_trial,
    student_self_activate_free_trial,
)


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

    def test_student_self_activates_free_trial(self):
        self.client.force_authenticate(user=self.student)
        res = self.client.post("/api/subscription/trial/request/", {}, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(res.data["status"], "trial_activated")
        self.assertTrue(res.data["billing"]["trial_active"])
        self.assertFalse(res.data["billing"]["can_request_trial"])
        self.assertTrue(res.data["billing"]["first_lesson_only"])
        self.assertEqual(res.data["billing"]["payment_summary"]["label"], "لم يدفع")
        self.assertFalse(res.data["billing"]["payment_summary"]["paid"])
        self.assertTrue(self.student.has_active_subscription)
        self.assertTrue(
            Payment.objects.filter(
                student=self.student, gateway_reference="SELF-TRIAL"
            ).exists()
        )
        mine = self.client.get("/api/subscription/")
        self.assertEqual(mine.status_code, 200, mine.data)
        self.assertEqual(mine.data["successful_payments"], [])
        # Idempotent second press while trial is active.
        res2 = self.client.post("/api/subscription/trial/request/", {}, format="json")
        self.assertEqual(res2.status_code, 201, res2.data)
        self.assertTrue(res2.data["billing"]["trial_active"])
        self.assertEqual(
            Payment.objects.filter(student=self.student, method=Payment.Method.TRIAL).count(),
            1,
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

    def test_admin_can_extend_and_cancel_trial(self):
        activate_free_trial(
            student=self.student,
            actor=self.admin,
            days=7,
            has_admin_notes=False,
        )
        self.client.force_authenticate(user=self.admin)
        extend = self.client.post(
            f"/api/admin/users/{self.student.id}/activate-trial/",
            {
                "start_date": "2026-12-11",
                "end_date": "2026-12-25",
                "has_admin_notes": False,
            },
            format="json",
        )
        self.assertEqual(extend.status_code, 201, extend.data)
        self.assertEqual(extend.data["billing"]["trial_days"], 15)
        self.assertEqual(
            Payment.objects.filter(student=self.student, method=Payment.Method.TRIAL).count(),
            1,
        )

        cancel = self.client.post(
            f"/api/admin/users/{self.student.id}/cancel-trial/",
            {},
            format="json",
        )
        self.assertEqual(cancel.status_code, 200, cancel.data)
        self.assertEqual(cancel.data["status"], "trial_cancelled")
        self.assertFalse(cancel.data["billing"]["trial_active"])
        self.assertTrue(cancel.data["billing"]["trial_ended"])
        self.student.refresh_from_db()
        self.assertFalse(self.student.has_active_subscription)

        # Student cannot self-activate again after a used/cancelled trial.
        self.client.force_authenticate(user=self.student)
        blocked = self.client.post("/api/subscription/trial/request/", {}, format="json")
        self.assertEqual(blocked.status_code, 400)

        # Admin can re-activate / lengthen after cancel.
        self.client.force_authenticate(user=self.admin)
        again = self.client.post(
            f"/api/admin/users/{self.student.id}/activate-trial/",
            {"days": 10, "has_admin_notes": False},
            format="json",
        )
        self.assertEqual(again.status_code, 201, again.data)
        self.assertTrue(again.data["billing"]["trial_active"])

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

    def test_cancel_helper_ends_trial_access(self):
        student_self_activate_free_trial(student=self.student, actor=self.student)
        cancel_free_trial(student=self.student, actor=self.admin)
        payload = billing_payload(self.student)
        self.assertFalse(payload["trial_active"])
        self.assertTrue(payload["trial_ended"])

    def test_register_starts_free_trial_immediately(self):
        res = self.client.post(
            "/api/auth/register/",
            {
                "full_name": "طالب جديد",
                "phone": "0500000099",
                "email": "new-signup@test.local",
                "password": "Passw0rd!",
                "region": "الرياض",
                "city": "الرياض",
                "school_name": "مدرسة",
                "school_type": "government",
                "gender": "male",
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201, res.data)
        student = User.objects.get(email="new-signup@test.local")
        payload = billing_payload(student)
        self.assertTrue(payload["trial_active"])
        self.assertTrue(student.has_active_subscription)
        login = self.client.post(
            "/api/auth/login/",
            {"email": "new-signup@test.local", "password": "Passw0rd!"},
            format="json",
        )
        self.assertEqual(login.status_code, 200, login.data)
        self.assertTrue(login.data["user"]["billing"]["trial_active"])
        self.assertTrue(login.data["user"]["has_active_subscription"])

    def test_signup_trial_keeps_remaining_days_from_creation(self):
        created = timezone.now() - timedelta(days=2)
        User.objects.filter(pk=self.student.pk).update(created_at=created)
        self.student.refresh_from_db()
        ensure_signup_free_trial(self.student)
        self.student.refresh_from_db()
        payload = billing_payload(self.student)
        self.assertTrue(payload["trial_active"])
        sub = self.student.subscriptions.order_by("-id").first()
        start_day = timezone.localtime(created).date()
        self.assertEqual(sub.end_date, start_day + timedelta(days=6))

    def test_elapsed_signup_week_does_not_reopen_access(self):
        created = timezone.now() - timedelta(days=10)
        User.objects.filter(pk=self.student.pk).update(created_at=created)
        self.student.refresh_from_db()
        ensure_signup_free_trial(self.student)
        self.student.refresh_from_db()
        payload = billing_payload(self.student)
        self.assertFalse(payload["trial_active"])
        self.assertTrue(payload["trial_ended"])
        self.assertFalse(self.student.has_active_subscription)
        self.assertFalse(self.student.subscriptions.exists())
