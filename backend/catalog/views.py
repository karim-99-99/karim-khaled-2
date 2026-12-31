from django.db import transaction
from django.db.models import Count, Prefetch
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response

from core.access import assert_teacher_can_edit_content as assert_teacher_can_manage_subject
from core.permissions import IsAdminOrReadOnly
from .models import Lesson, LessonManualUnlock, LessonSection, Subject
from .serializers import (
    LessonListSerializer,
    LessonSectionSerializer,
    LessonSerializer,
    SubjectSerializer,
    annotate_lesson_list,
)


def _subject_id_from(value):
    if value is None:
        return None
    return value.pk if hasattr(value, "pk") else int(value)


class SubjectViewSet(viewsets.ModelViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer
    permission_classes = [IsAdminOrReadOnly]

    @action(detail=True, methods=["get"])
    def lessons(self, request, pk=None):
        qs = annotate_lesson_list(
            Lesson.objects.filter(subject_id=pk, is_archived=False).select_related(
                "subject"
            )
        ).order_by("order_number", "id")
        return Response(
            LessonListSerializer(qs, many=True, context={"request": request}).data
        )


class LessonViewSet(viewsets.ModelViewSet):
    serializer_class = LessonSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve", "sections"):
            return [permissions.IsAuthenticated()]
        from core.permissions import IsTeacherOrAdmin

        return [IsTeacherOrAdmin()]

    def get_serializer_class(self):
        if self.action == "list":
            return LessonListSerializer
        return LessonSerializer

    def get_queryset(self):
        qs = annotate_lesson_list(
            Lesson.objects.filter(is_archived=False).select_related("subject")
        ).order_by("order_number", "id")
        if self.action == "retrieve":
            qs = qs.prefetch_related(
                Prefetch(
                    "sections",
                    queryset=LessonSection.objects.order_by("order_number", "id"),
                )
            )
        subject = self.request.query_params.get("subject")
        if subject:
            qs = qs.filter(subject_id=subject)
        return qs

    def retrieve(self, request, *args, **kwargs):
        lesson = self.get_object()
        data = self.get_serializer(lesson).data
        if data.get("schedule_locked"):
            # Soft payload for the friendly "يفتح يوم …" page; content APIs still 403.
            sections = []
            for s in data.get("sections") or []:
                sections.append({**s, "bunny_video_id": "", "pdf_url": ""})
            return Response(
                {
                    **data,
                    "bunny_video_id": "",
                    "pdf_url": "",
                    "sections": sections,
                    "detail": data.get("lock_label")
                    or "هذا الدرس مقفل حتى موعد حصته في جدول مجموعتك.",
                }
            )
        if data.get("is_locked"):
            sections = []
            for s in data.get("sections") or []:
                sections.append({**s, "bunny_video_id": "", "pdf_url": ""})
            from core.access import student_subject_allowed

            detail = "هذا الدرس يتطلب تفعيل الحساب من الإدارة أو الاشتراك."
            if not student_subject_allowed(request.user, lesson.subject):
                detail = "غير مشمولة في خطتك"
            data = {
                **data,
                "bunny_video_id": "",
                "pdf_url": "",
                "sections": sections,
                "detail": detail,
            }
        return Response(data)

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        """Atomically set lesson order: { subject, ordered_ids: [id, ...] }."""
        subject_id = request.data.get("subject")
        ordered_ids = request.data.get("ordered_ids") or []
        if not subject_id or not isinstance(ordered_ids, list) or not ordered_ids:
            return Response(
                {"detail": "أرسل subject و ordered_ids"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        assert_teacher_can_manage_subject(request.user, subject_id)
        ids = [int(x) for x in ordered_ids]
        found = set(
            Lesson.objects.filter(
                subject_id=subject_id, is_archived=False, id__in=ids
            ).values_list("id", flat=True)
        )
        if len(found) != len(ids):
            return Response(
                {"detail": "بعض الدروس غير موجودة في هذه المادة"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for i, lid in enumerate(ids):
                Lesson.objects.filter(id=lid).update(order_number=10000 + i)
            for i, lid in enumerate(ids):
                Lesson.objects.filter(id=lid).update(order_number=i + 1)
        rows = annotate_lesson_list(
            Lesson.objects.filter(subject_id=subject_id, is_archived=False).select_related(
                "subject"
            )
        ).order_by("order_number", "id")
        return Response(
            LessonListSerializer(rows, many=True, context={"request": request}).data
        )

    @action(detail=True, methods=["get", "post"])
    def sections(self, request, pk=None):
        lesson = self.get_object()
        if request.method == "GET":
            qs = lesson.sections.all().order_by("order_number", "id")
            data = LessonSectionSerializer(qs, many=True, context={"request": request}).data
            if lesson_locked_for(request.user, lesson):
                data = [{**s, "bunny_video_id": "", "pdf_url": ""} for s in data]
            return Response(data)

        assert_teacher_can_manage_subject(request.user, lesson.subject_id)
        ser = LessonSectionSerializer(data={**request.data, "lesson": lesson.id})
        ser.is_valid(raise_exception=True)
        order = ser.validated_data.get("order_number") or (lesson.sections.count() + 1)
        section = LessonSection.objects.create(
            lesson=lesson,
            title=ser.validated_data["title"],
            order_number=order,
            bunny_video_id=ser.validated_data.get("bunny_video_id", ""),
            pdf_url=ser.validated_data.get("pdf_url", ""),
        )
        return Response(
            LessonSectionSerializer(section, context={"request": request}).data,
            status=201,
        )

    def perform_create(self, serializer):
        user = self.request.user
        subject_id = _subject_id_from(serializer.validated_data.get("subject"))
        assert_teacher_can_manage_subject(user, subject_id)
        serializer.save(created_by=user)

    def perform_update(self, serializer):
        user = self.request.user
        subject_id = _subject_id_from(
            serializer.validated_data.get("subject", serializer.instance.subject_id)
        )
        assert_teacher_can_manage_subject(user, serializer.instance.subject_id)
        assert_teacher_can_manage_subject(user, subject_id)
        serializer.save()

    def perform_destroy(self, instance):
        assert_teacher_can_manage_subject(self.request.user, instance.subject_id)
        instance.delete()


def lesson_locked_for(user, lesson):
    from core.access import lesson_is_free_preview, user_has_full_content_access

    from core.access import student_subject_allowed, student_trial_expired_unpaid

    if not student_subject_allowed(user, lesson.subject):
        return True
    if student_trial_expired_unpaid(user):
        return True
    if getattr(user, "is_student", False):
        from billing.plan_engine import season_closed

        if season_closed(user):
            return True
    if user_has_full_content_access(user):
        return False
    return not lesson_is_free_preview(lesson)


class LessonSectionViewSet(viewsets.ModelViewSet):
    serializer_class = LessonSectionSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        from core.permissions import IsTeacherOrAdmin

        return [IsTeacherOrAdmin()]

    def get_queryset(self):
        qs = LessonSection.objects.select_related("lesson", "lesson__subject").order_by(
            "order_number", "id"
        )
        lesson = self.request.query_params.get("lesson")
        if lesson:
            qs = qs.filter(lesson_id=lesson)
        return qs

    def retrieve(self, request, *args, **kwargs):
        section = self.get_object()
        data = self.get_serializer(section).data
        if data.get("is_locked"):
            data = {
                **data,
                "bunny_video_id": "",
                "pdf_url": "",
                "detail": "هذه الحصة تتطلب تفعيل الحساب من الإدارة أو الاشتراك.",
            }
        return Response(data)

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        """Atomically set section order: { lesson, ordered_ids: [id, ...] }."""
        lesson_id = request.data.get("lesson")
        ordered_ids = request.data.get("ordered_ids") or []
        if not lesson_id or not isinstance(ordered_ids, list) or not ordered_ids:
            return Response(
                {"detail": "أرسل lesson و ordered_ids"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        lesson = Lesson.objects.filter(id=lesson_id).first()
        if not lesson:
            return Response({"detail": "الدرس غير موجود"}, status=status.HTTP_404_NOT_FOUND)
        assert_teacher_can_manage_subject(request.user, lesson.subject_id)
        ids = [int(x) for x in ordered_ids]
        found = set(
            LessonSection.objects.filter(lesson_id=lesson_id, id__in=ids).values_list(
                "id", flat=True
            )
        )
        if len(found) != len(ids):
            return Response(
                {"detail": "بعض العناوين الفرعية غير موجودة في هذا الدرس"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for i, sid in enumerate(ids):
                LessonSection.objects.filter(id=sid).update(order_number=10000 + i)
            for i, sid in enumerate(ids):
                LessonSection.objects.filter(id=sid).update(order_number=i + 1)
        rows = LessonSection.objects.filter(lesson_id=lesson_id).order_by(
            "order_number", "id"
        )
        return Response(
            LessonSectionSerializer(rows, many=True, context={"request": request}).data
        )

    def perform_create(self, serializer):
        lesson = serializer.validated_data["lesson"]
        assert_teacher_can_manage_subject(self.request.user, lesson.subject_id)
        if not serializer.validated_data.get("order_number"):
            serializer.save(order_number=lesson.sections.count() + 1)
        else:
            serializer.save()

    def perform_update(self, serializer):
        lesson = serializer.instance.lesson
        assert_teacher_can_manage_subject(self.request.user, lesson.subject_id)
        serializer.save()

    def perform_destroy(self, instance):
        assert_teacher_can_manage_subject(self.request.user, instance.lesson.subject_id)
        instance.delete()


@api_view(["GET", "POST", "DELETE"])
@permission_classes([permissions.IsAuthenticated])
def admin_lesson_unlocks(request):
    """Required #11: admin manually unlocks a lesson for one student."""
    if not request.user.is_admin_role:
        return Response({"detail": "المدير فقط"}, status=status.HTTP_403_FORBIDDEN)

    if request.method == "GET":
        student_id = request.query_params.get("student_id")
        qs = LessonManualUnlock.objects.select_related(
            "lesson", "lesson__subject", "student", "unlocked_by"
        )
        if student_id:
            qs = qs.filter(student_id=student_id)
        rows = [
            {
                "id": u.id,
                "student_id": u.student_id,
                "student_name": u.student.full_name,
                "lesson_id": u.lesson_id,
                "lesson_title": u.lesson.title,
                "subject_id": u.lesson.subject_id,
                "subject_name": u.lesson.subject.name if u.lesson.subject_id else "",
                "note": u.note,
                "unlocked_by": u.unlocked_by.full_name if u.unlocked_by_id else "",
                "created_at": u.created_at.isoformat(),
            }
            for u in qs.order_by("-created_at")[:200]
        ]
        return Response({"results": rows})

    if request.method == "DELETE":
        unlock_id = request.data.get("id") or request.query_params.get("id")
        student_id = request.data.get("student_id") or request.query_params.get(
            "student_id"
        )
        lesson_id = request.data.get("lesson_id") or request.query_params.get(
            "lesson_id"
        )
        qs = LessonManualUnlock.objects.all()
        if unlock_id:
            qs = qs.filter(id=unlock_id)
        elif student_id and lesson_id:
            qs = qs.filter(student_id=student_id, lesson_id=lesson_id)
        else:
            return Response(
                {"detail": "حدد id أو student_id+lesson_id"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        deleted, _ = qs.delete()
        return Response({"deleted": deleted})

    student_id = request.data.get("student_id")
    group_id = request.data.get("group_id")
    lesson_id = request.data.get("lesson_id")
    note = (request.data.get("note") or "").strip()[:200]
    if not lesson_id or (not student_id and not group_id):
        return Response(
            {"detail": "lesson_id وطالب أو مجموعة مطلوبان"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    from accounts.models import User
    from core.access import student_subject_allowed
    from core.plans import is_gold_student
    from groups.models import GroupStudent

    lesson = Lesson.objects.filter(id=lesson_id, is_archived=False).select_related("subject").first()
    if not lesson:
        return Response({"detail": "طالب أو درس غير موجود"}, status=status.HTTP_404_NOT_FOUND)
    if group_id:
        students = [
            link.student
            for link in GroupStudent.objects.filter(group_id=group_id).select_related("student")
            if link.student.role == User.Role.STUDENT and is_gold_student(link.student)
        ]
        if not students:
            return Response({"detail": "لا يوجد في المجموعة طالب اشتراكه مفعّل"}, status=400)
    else:
        student = User.objects.filter(id=student_id, role=User.Role.STUDENT).first()
        if not student:
            return Response({"detail": "طالب أو درس غير موجود"}, status=status.HTTP_404_NOT_FOUND)
        if not is_gold_student(student):
            return Response({"detail": "فتح الدروس للمشترك فقط"}, status=400)
        students = [student]
    opened = []
    for student in students:
        if not student_subject_allowed(student, lesson.subject):
            if not group_id:
                return Response({"detail": "المادة ليست ضمن خطة الطالب"}, status=400)
            continue
        LessonManualUnlock.objects.update_or_create(
            student=student,
            lesson=lesson,
            defaults={"unlocked_by": request.user, "note": note},
        )
        opened.append(student.id)
    if not opened:
        return Response({"detail": "المادة ليست ضمن خطة الطالب"}, status=400)
    student = students[0]
    row = LessonManualUnlock.objects.get(student=student, lesson=lesson)
    created = True
    return Response(
        {
            "id": row.id,
            "created": created,
            "student_id": student.id,
            "lesson_id": lesson.id,
            "detail": "تم فتح الدرس للطالب" if len(opened) == 1 else f"تم فتح الدرس لـ {len(opened)} طلاب",
            "opened": opened,
        },
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["GET"])
def admin_lesson_board(request):
    if not request.user.is_admin_role:
        return Response({"detail": "المدير فقط"}, status=status.HTTP_403_FORBIDDEN)
    from accounts.models import User
    from core.access import student_subject_allowed
    from core.time_rules import RIYADH, is_lesson_unlocked, to_riyadh
    from groups.models import GroupStudent
    from scheduling.models import Session

    subject = Subject.objects.filter(id=request.query_params.get("subject_id")).first()
    if not subject:
        return Response({"detail": "اختر المادة"}, status=400)
    student = None
    group_id = request.query_params.get("group_id")
    if request.query_params.get("student_id"):
        student = User.objects.filter(id=request.query_params.get("student_id"), role=User.Role.STUDENT).first()
        if not student:
            return Response({"detail": "الطالب غير موجود"}, status=404)
        if not student_subject_allowed(student, subject):
            return Response({"detail": "المادة ليست ضمن خطة الطالب", "lessons": []}, status=400)
    lessons = []
    for lesson in Lesson.objects.filter(subject=subject, is_archived=False).order_by("order_number", "id"):
        state = "لم يُحدد موعده"
        opened = False
        if student:
            opened = is_lesson_unlocked(student, lesson)
            manual = LessonManualUnlock.objects.filter(student=student, lesson=lesson).exists()
            if manual:
                state = "فتحته قبل موعده"
            elif opened:
                state = "مفتوح في موعده"
            else:
                session = Session.objects.filter(lesson=lesson, group_id__in=GroupStudent.objects.filter(student=student).values("group_id")).order_by("start_time").first()
                if session:
                    local = to_riyadh(session.start_time) or session.start_time
                    months = "يناير فبراير مارس أبريل مايو يونيو يوليو أغسطس سبتمبر أكتوبر نوفمبر ديسمبر".split()
                    state = f"يفتح لوحده يوم {local.day} {months[local.month - 1]}"
        elif group_id:
            members = list(GroupStudent.objects.filter(group_id=group_id).values_list("student_id", flat=True))
            open_count = sum(1 for sid in members if is_lesson_unlocked(User.objects.get(id=sid), lesson))
            opened = bool(members) and open_count == len(members)
            state = "مفتوح للمجموعة كلها" if opened else f"مفتوح لـ {open_count} من {len(members)}"
        lessons.append({
            "id": lesson.id,
            "order_number": lesson.order_number,
            "title": lesson.title,
            "open": opened,
            "state": state,
        })
    return Response({"lessons": lessons})
