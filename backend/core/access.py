"""Free-tier / full-content access helpers.

Until a student activates the free week (self-serve) / an admin activates them,
or they subscribe — they may browse but only the first lesson of each subject
(foundation, homework, collections). Later lessons stay locked.
FREE_TIER_QUESTION_LIMIT still caps teacher tests outside that preview.

Active free-week trial (before installment 1 is paid) stays limited to the
first lesson per subject: videos + educational materials (same preview gate).
"""

from django.conf import settings
from django.utils import timezone


def _billing_profile(user):
    if user is None:
        return None
    profile = getattr(user, "billing_profile", None)
    if profile is not None:
        return profile
    try:
        from billing.models import StudentBillingProfile

        profile = StudentBillingProfile.objects.filter(student_id=user.id).first()
        if profile is not None:
            try:
                user.billing_profile = profile
            except Exception:
                pass
        return profile
    except Exception:
        return None


def student_on_free_trial_preview(user) -> bool:
    """
    True while the student's free week is active and installment 1 is unpaid.
    Content stays at first-lesson preview (videos + materials) until they pay.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_student", False):
        return False
    profile = _billing_profile(user)
    if profile is None:
        return False
    if profile.installment_1_paid_at:
        return False
    if not profile.trial_started_at or not profile.trial_ends_at:
        return False
    now = timezone.now()
    return profile.trial_started_at <= now < profile.trial_ends_at


def student_trial_expired_unpaid(user) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if not getattr(user, "is_student", False):
        return False
    profile = _billing_profile(user)
    if profile is None or not profile.trial_ends_at:
        return False
    if profile.installment_1_paid_at:
        return False
    from billing.plan_engine import any_installment_paid

    if any_installment_paid(profile):
        return False
    return timezone.now() >= profile.trial_ends_at


def student_subject_allowed(user, subject) -> bool:
    """Gold opens every subject. A paid diamond plan opens only its subjects."""
    if user is None or not getattr(user, "is_student", False):
        return True
    from billing.models import StudentPlanLock

    lock = (
        StudentPlanLock.objects.filter(student_id=user.id, status=StudentPlanLock.Status.ACTIVE)
        .order_by("-locked_at")
        .first()
    )
    if lock is None or lock.kind != StudentPlanLock.Kind.DIAMOND:
        return True
    allowed = {str(item) for item in (lock.subjects or [])}
    aliases = {
        "bio": "biology",
        "biology": "biology",
        "phys": "physics",
        "physics": "physics",
        "chem": "chemistry",
        "chemistry": "chemistry",
        "math": "math",
    }
    keys = {
        str(getattr(subject, "theme_key", "") or ""),
        str(getattr(subject, "slug", "") or ""),
        str(getattr(subject, "id", "") or ""),
        str(subject or ""),
    }
    normalized = {aliases.get(key, key) for key in keys if key}
    allowed_norm = {aliases.get(key, key) for key in allowed}
    return bool(normalized & allowed_norm)


def user_has_full_content_access(user) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_teacher", False) or getattr(user, "is_admin_role", False):
        return True
    if student_on_free_trial_preview(user):
        return False
    return bool(getattr(user, "has_active_subscription", False))


def lesson_is_free_preview(lesson) -> bool:
    """First lesson of a subject (by order) or explicitly marked free."""
    if lesson is None:
        return False
    if getattr(lesson, "is_free_preview", False):
        return True
    return getattr(lesson, "order_number", None) == 1


def free_question_limit() -> int:
    return int(getattr(settings, "FREE_TIER_QUESTION_LIMIT", 10))


def teacher_account_subject_ids(user):
    """
    Subjects configured on the teacher account (taught_subject + explicit roles).
    Does NOT include GroupTeacher links — those must not invent new subjects.
    """
    if user is None:
        return set()
    if getattr(user, "is_admin_role", False):
        from catalog.models import Subject

        return set(Subject.objects.values_list("id", flat=True))
    from groups.models import TeacherSubjectRole

    ids = set(
        TeacherSubjectRole.objects.filter(teacher=user).values_list(
            "subject_id", flat=True
        )
    )
    if getattr(user, "taught_subject_id", None):
        ids.add(user.taught_subject_id)
    return {i for i in ids if i is not None}


def teacher_subject_ids(user):
    """Subjects a teacher may teach/view: GroupTeacher links + account subjects."""
    if user is None:
        return set()
    if getattr(user, "is_admin_role", False):
        from catalog.models import Subject

        return set(Subject.objects.values_list("id", flat=True))
    from groups.models import GroupTeacher

    ids = set(
        GroupTeacher.objects.filter(teacher=user).values_list("subject_id", flat=True)
    )
    ids |= teacher_account_subject_ids(user)
    return {i for i in ids if i is not None}


def teacher_role_for_subject(user, subject_id) -> str | None:
    """Return 'main' | 'secondary' | None for this teacher+subject."""
    if user is None:
        return None
    if getattr(user, "is_admin_role", False):
        return "main"
    try:
        sid = int(subject_id)
    except (TypeError, ValueError):
        return None
    from groups.models import TeacherSubjectRole

    row = TeacherSubjectRole.objects.filter(teacher=user, subject_id=sid).first()
    if row:
        if row.role == TeacherSubjectRole.Role.MAIN:
            return "main"
        # Critical #11: a stale "secondary" row on the teacher's own taught
        # subject (often left after wrong group/subject links) must not hide
        # them as secondary when no other main exists for that subject.
        if getattr(user, "taught_subject_id", None) == sid:
            other_main = (
                TeacherSubjectRole.objects.filter(
                    subject_id=sid, role=TeacherSubjectRole.Role.MAIN
                )
                .exclude(teacher_id=user.id)
                .exists()
            )
            if not other_main:
                TeacherSubjectRole.objects.filter(pk=row.pk).update(
                    role=TeacherSubjectRole.Role.MAIN
                )
                return "main"
        return "secondary"
    # Legacy: taught_subject without explicit role → treat as main for that subject
    if getattr(user, "taught_subject_id", None) == sid:
        return "main"
    if sid in teacher_subject_ids(user):
        return "secondary"
    return None


def teacher_can_manage_subject(user, subject_id) -> bool:
    """Can view/teach the subject (main or secondary)."""
    if user is None:
        return False
    if getattr(user, "is_admin_role", False):
        return True
    if not getattr(user, "is_teacher", False):
        return False
    try:
        sid = int(subject_id)
    except (TypeError, ValueError):
        return False
    return sid in teacher_subject_ids(user)


def teacher_can_edit_content(user, subject_id) -> bool:
    """Main teacher (or admin) only — content, homework, questions, task links."""
    if user is None:
        return False
    if getattr(user, "is_admin_role", False):
        return True
    if not getattr(user, "is_teacher", False):
        return False
    return teacher_role_for_subject(user, subject_id) == "main"


def assert_teacher_can_manage_subject(user, subject_id):
    from rest_framework.exceptions import PermissionDenied

    if not teacher_can_manage_subject(user, subject_id):
        raise PermissionDenied("يمكنك إدارة دروس وأسئلتك في مادتك المخصصة فقط")


def assert_teacher_can_edit_content(user, subject_id):
    from rest_framework.exceptions import PermissionDenied

    if not teacher_can_edit_content(user, subject_id):
        raise PermissionDenied(
            "تعديل المحتوى متاح للمدرس الأساسي (أو المدير) فقط — المدرس الثانوي للعرض فقط."
        )


def assign_teacher_subject_role(teacher, subject, role: str = "secondary"):
    """
    Upsert TeacherSubjectRole. If role=main, demote any previous main for that subject.
    Keeps legacy User.taught_subject aligned with the teacher's main subject (if any).
    """
    from django.db import transaction

    from groups.models import TeacherSubjectRole

    if role not in (
        TeacherSubjectRole.Role.MAIN,
        TeacherSubjectRole.Role.SECONDARY,
    ):
        raise ValueError("role must be main or secondary")

    with transaction.atomic():
        if role == TeacherSubjectRole.Role.MAIN:
            TeacherSubjectRole.objects.filter(
                subject=subject, role=TeacherSubjectRole.Role.MAIN
            ).exclude(teacher=teacher).update(role=TeacherSubjectRole.Role.SECONDARY)

        TeacherSubjectRole.objects.update_or_create(
            teacher=teacher,
            subject=subject,
            defaults={"role": role},
        )

        if role == TeacherSubjectRole.Role.MAIN:
            if teacher.taught_subject_id != getattr(subject, "id", subject):
                teacher.taught_subject = subject
                teacher.save(update_fields=["taught_subject"])
        elif teacher.taught_subject_id == getattr(subject, "id", subject):
            # Demoted from main on this subject — clear legacy pointer if it pointed here.
            other_main = (
                TeacherSubjectRole.objects.filter(
                    teacher=teacher, role=TeacherSubjectRole.Role.MAIN
                )
                .exclude(subject=subject)
                .select_related("subject")
                .first()
            )
            teacher.taught_subject = other_main.subject if other_main else None
            teacher.save(update_fields=["taught_subject"])


def subjects_missing_main_teacher():
    """Subject ids that currently have no TeacherSubjectRole(main)."""
    from catalog.models import Subject
    from groups.models import TeacherSubjectRole

    with_main = set(
        TeacherSubjectRole.objects.filter(role=TeacherSubjectRole.Role.MAIN).values_list(
            "subject_id", flat=True
        )
    )
    return list(
        Subject.objects.exclude(id__in=with_main)
        .order_by("order", "id")
        .values("id", "name")
    )