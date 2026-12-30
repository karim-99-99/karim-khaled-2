import random

from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from catalog.models import Lesson, Subject
from core.access import (
    assert_teacher_can_edit_content as assert_teacher_can_manage_subject,
    assert_teacher_can_manage_subject as assert_teacher_can_teach_subject,
    free_question_limit,
    lesson_is_free_preview,
    teacher_subject_ids,
    user_has_full_content_access,
)
from core.permissions import IsTeacherOrAdmin
from groups.models import GroupStudent, GroupTeacher
from .models import (
    CollectionQuestion,
    CollectionSubLesson,
    Exam,
    ExamAnswer,
    ExamLesson,
    HomeworkQuestion,
    HomeworkSubLesson,
    StudentPracticeAnswer,
    TeacherTest,
    TeacherTestLesson,
    TeacherTestQuestion,
)
from .question_import import parse_upload
from .serializers import (
    CollectionQuestionSerializer,
    CollectionSubLessonSerializer,
    ExamAnswerReviewSerializer,
    ExamSerializer,
    HomeworkPublicSerializer,
    HomeworkQuestionSerializer,
    HomeworkSubLessonSerializer,
    QuestionPublicSerializer,
    TeacherTestSerializer,
    TeacherTestWriteSerializer,
)


# ---- Preset difficulty ratios for teacher tests (easy, medium, hard) ----
PRESET_RATIOS = {
    "easy": (0.70, 0.20, 0.10),
    "medium": (0.35, 0.45, 0.20),
    "hard": (0.20, 0.40, 0.40),
}


def _teacher_scope(user):
    """(group_ids, subject_ids) a teacher is allowed to manage."""
    links = GroupTeacher.objects.filter(teacher=user)
    group_ids = set(links.values_list("group_id", flat=True))
    subject_ids = set(links.values_list("subject_id", flat=True))
    return group_ids, subject_ids


def _next_question_order(
    model, *, lesson_id, section_id=None, sub_lesson_id=None, homework_sub_lesson_id=None
):
    qs = model.objects.filter(lesson_id=lesson_id)
    if section_id is not None:
        qs = qs.filter(section_id=section_id)
    field_names = [f.name for f in model._meta.get_fields()]
    if "sub_lesson" in field_names:
        if sub_lesson_id is None:
            qs = qs.filter(sub_lesson__isnull=True)
        else:
            qs = qs.filter(sub_lesson_id=sub_lesson_id)
    if "homework_sub_lesson" in field_names and homework_sub_lesson_id is not None:
        if homework_sub_lesson_id in (0, "none"):
            qs = qs.filter(homework_sub_lesson__isnull=True)
        else:
            qs = qs.filter(homework_sub_lesson_id=homework_sub_lesson_id)
    last = qs.order_by("-order_number", "-id").values_list("order_number", flat=True).first()
    return (last or 0) + 1


class TeacherQuestionMixin:
    permission_classes = [IsTeacherOrAdmin]

    def get_queryset(self):
        user = self.request.user
        qs = self.model.objects.all()
        # A teacher manages the questions THEY authored (not group-bound).
        if not user.is_admin_role:
            qs = qs.filter(created_by=user)
        for field in ("group", "subject", "lesson", "section", "difficulty"):
            val = self.request.query_params.get(field)
            if val and field in [f.name for f in self.model._meta.get_fields()]:
                qs = qs.filter(**{field: val})
        return qs.order_by("order_number", "id")

    def perform_create(self, serializer):
        user = self.request.user
        subject = serializer.validated_data.get("subject")
        subject_id = subject.pk if hasattr(subject, "pk") else subject
        assert_teacher_can_manage_subject(user, subject_id)
        serializer.save(created_by=user)

    def perform_update(self, serializer):
        user = self.request.user
        subject = serializer.validated_data.get("subject", serializer.instance.subject_id)
        subject_id = subject.pk if hasattr(subject, "pk") else subject
        assert_teacher_can_manage_subject(user, serializer.instance.subject_id)
        assert_teacher_can_manage_subject(user, subject_id)
        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user
        assert_teacher_can_manage_subject(user, instance.subject_id)
        if not user.is_admin_role and instance.created_by_id not in (None, user.id):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("لا يمكنك حذف سؤال أنشأه مدرس آخر")
        instance.delete()


class HomeworkQuestionViewSet(TeacherQuestionMixin, viewsets.ModelViewSet):
    """تأسيس: مكتبة واجبات عامة للمادة (Task 16) — بدون ربط مجموعة."""

    model = HomeworkQuestion
    serializer_class = HomeworkQuestionSerializer
    pagination_class = None

    def get_queryset(self):
        user = self.request.user
        qs = self.model.objects.all()
        if not user.is_admin_role:
            qs = qs.filter(subject_id__in=teacher_subject_ids(user))
        for field in ("subject", "lesson", "section", "difficulty"):
            val = self.request.query_params.get(field)
            if val:
                qs = qs.filter(**{field: val})
        hw_sub = self.request.query_params.get("homework_sub_lesson")
        if hw_sub == "none":
            qs = qs.filter(homework_sub_lesson__isnull=True)
        elif hw_sub and str(hw_sub).isdigit():
            qs = qs.filter(homework_sub_lesson_id=int(hw_sub))
        return qs.order_by("order_number", "id")

    def perform_create(self, serializer):
        user = self.request.user
        subject = serializer.validated_data.get("subject")
        subject_id = subject.pk if hasattr(subject, "pk") else subject
        assert_teacher_can_manage_subject(user, subject_id)
        lesson = serializer.validated_data.get("lesson")
        section = serializer.validated_data.get("section")
        hw_sub = serializer.validated_data.get("homework_sub_lesson")
        lesson_id = lesson.pk if hasattr(lesson, "pk") else lesson
        section_id = section.pk if section is not None and hasattr(section, "pk") else section
        hw_sub_id = hw_sub.pk if hw_sub is not None and hasattr(hw_sub, "pk") else hw_sub
        extras = {"group": None}
        if not serializer.validated_data.get("order_number"):
            extras["order_number"] = _next_question_order(
                HomeworkQuestion,
                lesson_id=lesson_id,
                section_id=section_id,
                homework_sub_lesson_id=hw_sub_id if hw_sub_id is not None else "none",
            )
        serializer.save(created_by=user, **extras)

    def perform_update(self, serializer):
        user = self.request.user
        subject = serializer.validated_data.get("subject", serializer.instance.subject_id)
        subject_id = subject.pk if hasattr(subject, "pk") else subject
        assert_teacher_can_manage_subject(user, serializer.instance.subject_id)
        assert_teacher_can_manage_subject(user, subject_id)
        serializer.save(group=None)

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        """
        { lesson, homework_sub_lesson|section (optional), ordered_ids: [id, ...] }
        """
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
        try:
            ids = [int(x) for x in ordered_ids]
        except (TypeError, ValueError):
            return Response(
                {"detail": "ordered_ids غير صالحة"}, status=status.HTTP_400_BAD_REQUEST
            )
        qs = HomeworkQuestion.objects.filter(lesson_id=lesson.id, id__in=ids)
        if "homework_sub_lesson" in request.data:
            hw_sub = request.data.get("homework_sub_lesson")
            if hw_sub in (None, "", "none"):
                qs = qs.filter(homework_sub_lesson__isnull=True)
            else:
                qs = qs.filter(homework_sub_lesson_id=int(hw_sub))
        elif "section" in request.data:
            section = request.data.get("section")
            if section in (None, "", "none"):
                qs = qs.filter(section__isnull=True)
            else:
                qs = qs.filter(section_id=int(section))
        found = set(qs.values_list("id", flat=True))
        if len(found) != len(ids):
            return Response(
                {"detail": "بعض الأسئلة غير موجودة في هذا النطاق"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for i, qid in enumerate(ids):
                HomeworkQuestion.objects.filter(id=qid).update(order_number=i + 1)
        out = self.get_serializer(
            HomeworkQuestion.objects.filter(id__in=ids).order_by("order_number", "id"),
            many=True,
        ).data
        return Response(out)

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        """
        مسح كل أسئلة نطاق معيّن:
          { lesson } → كل أسئلة الدرس
          { homework_sub_lesson } → عنوان واجب واحد
          { section } → legacy عنوان فيديو
        """
        lesson_id = request.data.get("lesson")
        section_id = request.data.get("section")
        hw_sub_id = request.data.get("homework_sub_lesson")
        if not lesson_id and not section_id and not hw_sub_id:
            return Response(
                {"detail": "أرسل lesson أو homework_sub_lesson أو section"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        qs = HomeworkQuestion.objects.all()
        if hw_sub_id:
            qs = qs.filter(homework_sub_lesson_id=hw_sub_id)
            sample = qs.first() or HomeworkSubLesson.objects.filter(id=hw_sub_id).first()
            if sample:
                sid = getattr(sample, "subject_id", None) or sample.lesson.subject_id
                assert_teacher_can_manage_subject(request.user, sid)
        elif section_id:
            qs = qs.filter(section_id=section_id)
            sample = qs.first()
            if sample:
                assert_teacher_can_manage_subject(request.user, sample.subject_id)
            elif lesson_id:
                lesson = Lesson.objects.filter(id=lesson_id).first()
                if lesson:
                    assert_teacher_can_manage_subject(request.user, lesson.subject_id)
        else:
            lesson = Lesson.objects.filter(id=lesson_id).first()
            if not lesson:
                return Response({"detail": "الدرس غير موجود"}, status=status.HTTP_404_NOT_FOUND)
            assert_teacher_can_manage_subject(request.user, lesson.subject_id)
            qs = qs.filter(lesson_id=lesson.id)
        deleted, _ = qs.delete()
        return Response({"deleted": deleted})


class CollectionQuestionViewSet(TeacherQuestionMixin, viewsets.ModelViewSet):
    """تجميعات: بنك عام يظهر لكل طلاب المادة."""

    model = CollectionQuestion
    serializer_class = CollectionQuestionSerializer
    pagination_class = None

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsTeacherOrAdmin()]

    def get_queryset(self):
        user = self.request.user
        qs = self.model.objects.all()
        if getattr(user, "is_student", False):
            qs = qs.filter(needs_review=False)
            if not user_has_full_content_access(user):
                qs = qs.filter(lesson__order_number=1)
        elif not user.is_admin_role:
            qs = qs.filter(subject_id__in=teacher_subject_ids(user))
        for field in ("group", "subject", "lesson", "section", "difficulty"):
            val = self.request.query_params.get(field)
            if val and field in [f.name for f in self.model._meta.get_fields()]:
                qs = qs.filter(**{field: val})
        sub_lesson = self.request.query_params.get("sub_lesson")
        if sub_lesson == "none":
            qs = qs.filter(sub_lesson__isnull=True)
        elif sub_lesson and sub_lesson.isdigit():
            qs = qs.filter(sub_lesson_id=int(sub_lesson))
        return qs.order_by("order_number", "id")

    def perform_create(self, serializer):
        user = self.request.user
        subject = serializer.validated_data.get("subject")
        subject_id = subject.pk if hasattr(subject, "pk") else subject
        assert_teacher_can_manage_subject(user, subject_id)
        lesson = serializer.validated_data.get("lesson")
        sub = serializer.validated_data.get("sub_lesson")
        lesson_id = lesson.pk if hasattr(lesson, "pk") else lesson
        sub_id = sub.pk if sub is not None and hasattr(sub, "pk") else sub
        extras = {"group": None}
        if not serializer.validated_data.get("order_number"):
            extras["order_number"] = _next_question_order(
                CollectionQuestion, lesson_id=lesson_id, sub_lesson_id=sub_id
            )
        serializer.save(created_by=user, **extras)

    def perform_update(self, serializer):
        user = self.request.user
        subject = serializer.validated_data.get("subject", serializer.instance.subject_id)
        subject_id = subject.pk if hasattr(subject, "pk") else subject
        assert_teacher_can_manage_subject(user, serializer.instance.subject_id)
        assert_teacher_can_manage_subject(user, subject_id)
        serializer.save(group=None)

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        """
        { lesson, sub_lesson?: null|"none"|id, ordered_ids: [id, ...] }
        بدون sub_lesson = إعادة ترتيب القائمة المُرسلة كما هي (نفس النطاق).
        """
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
        try:
            ids = [int(x) for x in ordered_ids]
        except (TypeError, ValueError):
            return Response(
                {"detail": "ordered_ids غير صالحة"}, status=status.HTTP_400_BAD_REQUEST
            )
        qs = CollectionQuestion.objects.filter(lesson_id=lesson.id, id__in=ids)
        if "sub_lesson" in request.data:
            sub = request.data.get("sub_lesson")
            if sub in (None, "", "none"):
                qs = qs.filter(sub_lesson__isnull=True)
            else:
                qs = qs.filter(sub_lesson_id=int(sub))
        found = set(qs.values_list("id", flat=True))
        if len(found) != len(ids):
            return Response(
                {"detail": "بعض الأسئلة غير موجودة في هذا النطاق"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for i, qid in enumerate(ids):
                CollectionQuestion.objects.filter(id=qid).update(order_number=i + 1)
        out = self.get_serializer(
            CollectionQuestion.objects.filter(id__in=ids).order_by("order_number", "id"),
            many=True,
        ).data
        return Response(out)

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        """
        مسح أسئلة التجميع في نطاق:
          { lesson } → كل أسئلة الدرس (رئيسي + فروع)
          { lesson, sub_lesson: "none" } → الأسئلة المباشرة تحت الدرس فقط
          { lesson, sub_lesson: id } → أسئلة درس فرعي
        """
        lesson_id = request.data.get("lesson")
        if not lesson_id:
            return Response({"detail": "أرسل lesson"}, status=status.HTTP_400_BAD_REQUEST)
        lesson = Lesson.objects.filter(id=lesson_id).first()
        if not lesson:
            return Response({"detail": "الدرس غير موجود"}, status=status.HTTP_404_NOT_FOUND)
        assert_teacher_can_manage_subject(request.user, lesson.subject_id)
        qs = CollectionQuestion.objects.filter(lesson_id=lesson.id)
        if "sub_lesson" in request.data:
            sub = request.data.get("sub_lesson")
            if sub in (None, "", "none"):
                qs = qs.filter(sub_lesson__isnull=True)
            else:
                try:
                    qs = qs.filter(sub_lesson_id=int(sub))
                except (TypeError, ValueError):
                    return Response(
                        {"detail": "sub_lesson غير صالح"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
        deleted, _ = qs.delete()
        return Response({"deleted": deleted})


class CollectionSubLessonViewSet(viewsets.ModelViewSet):
    """دروس فرعية اختيارية داخل درس تجميعات: ?lesson=<id>"""

    serializer_class = CollectionSubLessonSerializer
    pagination_class = None

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsTeacherOrAdmin()]

    def get_queryset(self):
        qs = CollectionSubLesson.objects.select_related("lesson").annotate(
            _question_count=Count(
                "questions", filter=Q(questions__needs_review=False), distinct=True
            )
        )
        lesson = self.request.query_params.get("lesson")
        if lesson and lesson.isdigit():
            qs = qs.filter(lesson_id=int(lesson))
        subject = self.request.query_params.get("subject")
        if subject and subject.isdigit():
            qs = qs.filter(lesson__subject_id=int(subject))
        return qs.order_by("lesson__order_number", "lesson_id", "order_number", "id")

    def perform_create(self, serializer):
        lesson = serializer.validated_data["lesson"]
        assert_teacher_can_manage_subject(self.request.user, lesson.subject_id)
        if serializer.validated_data.get("order_number"):
            serializer.save()
        else:
            serializer.save(order_number=lesson.collection_sub_lessons.count() + 1)

    def perform_update(self, serializer):
        instance = serializer.instance
        assert_teacher_can_manage_subject(self.request.user, instance.lesson.subject_id)
        new_lesson = serializer.validated_data.get("lesson")
        if new_lesson is not None and new_lesson.id != instance.lesson_id:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"lesson": "لا يمكن نقل الدرس الفرعي لدرس آخر"})
        serializer.save()

    def perform_destroy(self, instance):
        assert_teacher_can_manage_subject(self.request.user, instance.lesson.subject_id)
        instance.delete()

    @action(detail=False, methods=["post"])
    def reorder(self, request):
        """{ lesson, ordered_ids: [id, ...] }"""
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
        try:
            ids = [int(x) for x in ordered_ids]
        except (TypeError, ValueError):
            return Response(
                {"detail": "ordered_ids غير صالحة"}, status=status.HTTP_400_BAD_REQUEST
            )
        found = set(
            CollectionSubLesson.objects.filter(lesson_id=lesson.id, id__in=ids).values_list(
                "id", flat=True
            )
        )
        if len(found) != len(ids):
            return Response(
                {"detail": "بعض الدروس الفرعية غير موجودة في هذا الدرس"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for i, sid in enumerate(ids):
                CollectionSubLesson.objects.filter(id=sid).update(order_number=i + 1)
        return Response(self.get_serializer(self.get_queryset().filter(lesson_id=lesson.id), many=True).data)


class HomeworkSubLessonViewSet(viewsets.ModelViewSet):
    """عناوين واجبات تحت درس تأسيس (مكتبة عامة): ?lesson=<id>"""

    serializer_class = HomeworkSubLessonSerializer
    pagination_class = None

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsTeacherOrAdmin()]

    def get_queryset(self):
        qs = HomeworkSubLesson.objects.select_related("lesson").annotate(
            _question_count=Count(
                "questions", filter=Q(questions__needs_review=False), distinct=True
            )
        )
        lesson = self.request.query_params.get("lesson")
        if lesson and lesson.isdigit():
            qs = qs.filter(lesson_id=int(lesson))
        subject = self.request.query_params.get("subject")
        if subject and subject.isdigit():
            qs = qs.filter(lesson__subject_id=int(subject))
        return qs.order_by("lesson__order_number", "lesson_id", "order_number", "id")

    def perform_create(self, serializer):
        lesson = serializer.validated_data["lesson"]
        assert_teacher_can_manage_subject(self.request.user, lesson.subject_id)
        if serializer.validated_data.get("order_number"):
            serializer.save()
        else:
            serializer.save(order_number=lesson.homework_sub_lessons.count() + 1)

    def perform_update(self, serializer):
        instance = serializer.instance
        assert_teacher_can_manage_subject(self.request.user, instance.lesson.subject_id)
        new_lesson = serializer.validated_data.get("lesson")
        if new_lesson is not None and new_lesson.id != instance.lesson_id:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"lesson": "لا يمكن نقل عنوان الواجب لدرس آخر"})
        serializer.save()

    def perform_destroy(self, instance):
        assert_teacher_can_manage_subject(self.request.user, instance.lesson.subject_id)
        instance.delete()

    @action(detail=False, methods=["post"])
    def reorder(self, request):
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
        try:
            ids = [int(x) for x in ordered_ids]
        except (TypeError, ValueError):
            return Response(
                {"detail": "ordered_ids غير صالحة"}, status=status.HTTP_400_BAD_REQUEST
            )
        found = set(
            HomeworkSubLesson.objects.filter(lesson_id=lesson.id, id__in=ids).values_list(
                "id", flat=True
            )
        )
        if len(found) != len(ids):
            return Response(
                {"detail": "بعض عناوين الواجبات غير موجودة في هذا الدرس"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            for i, sid in enumerate(ids):
                HomeworkSubLesson.objects.filter(id=sid).update(order_number=i + 1)
        return Response(
            self.get_serializer(self.get_queryset().filter(lesson_id=lesson.id), many=True).data
        )


IMPORT_MAX_FILE_BYTES = 5 * 1024 * 1024  # 5MB


class ImportCollectionQuestionsView(APIView):
    """
    رفع ملف أسئلة (Word .docx أو نصي .txt) إلى بنك تجميعات درس معيّن.

    POST multipart:
      file:       الملف
      lesson:     معرّف الدرس
      sub_lesson: معرّف الدرس الفرعي (اختياري)
      mode:       preview (افتراضي — معاينة بدون حفظ) | commit (حفظ فعلي)

    الأسئلة الناقصة تُحفظ بعلامة needs_review ولا تظهر للطلاب حتى يعتمدها المدرس.
    """

    permission_classes = [IsTeacherOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        lesson_id = request.data.get("lesson")
        lesson = (
            Lesson.objects.filter(id=lesson_id).select_related("subject").first()
            if lesson_id
            else None
        )
        if not lesson:
            return Response(
                {"detail": "الدرس غير موجود"}, status=status.HTTP_400_BAD_REQUEST
            )
        assert_teacher_can_manage_subject(request.user, lesson.subject_id)

        sub_lesson_id = request.data.get("sub_lesson")
        sub_lesson = None
        if sub_lesson_id not in (None, ""):
            sub_lesson = CollectionSubLesson.objects.filter(
                id=sub_lesson_id, lesson_id=lesson.id
            ).first()
            if not sub_lesson:
                return Response(
                    {"detail": "الدرس الفرعي لا ينتمي لهذا الدرس"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response(
                {"detail": "ارفع ملف Word (.docx) أو ملف نصي (.txt)"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if uploaded.size > IMPORT_MAX_FILE_BYTES:
            return Response(
                {"detail": "حجم الملف أكبر من 5MB"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            questions, errors = parse_upload(uploaded)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        summary = {
            "total": len(questions) + len(errors),
            "ready": sum(1 for q in questions if not q["needs_review"]),
            "needs_review": sum(1 for q in questions if q["needs_review"]),
            "rejected": len(errors),
        }

        mode = (request.data.get("mode") or "preview").strip().lower()
        if mode != "commit":
            return Response(
                {"mode": "preview", "summary": summary, "questions": questions,
                 "errors": errors}
            )

        if not questions:
            return Response(
                {"detail": "لا توجد أسئلة صالحة في الملف", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        start_order = _next_question_order(
            CollectionQuestion,
            lesson_id=lesson.id,
            sub_lesson_id=sub_lesson.id if sub_lesson else None,
        )
        created = CollectionQuestion.objects.bulk_create(
            [
                CollectionQuestion(
                    subject_id=lesson.subject_id,
                    lesson=lesson,
                    sub_lesson=sub_lesson,
                    created_by=request.user,
                    group=None,
                    order_number=start_order + i,
                    text=q["text"],
                    options=q["options"],
                    correct_answer=q["correct_answer"],
                    difficulty=q["difficulty"],
                    question_year=q["question_year"],
                    teacher_tier=q.get("teacher_tier") or "",
                    explanation=q["explanation"],
                    written_correction=q["explanation"],
                    video_bunny_id=q["video_bunny_id"],
                    needs_review=q["needs_review"],
                    review_notes=q["review_notes"],
                )
                for i, q in enumerate(questions)
            ]
        )
        return Response(
            {
                "mode": "commit",
                "summary": summary,
                "created": len(created),
                "errors": errors,
            },
            status=status.HTTP_201_CREATED,
        )


class ImportHomeworkQuestionsView(APIView):
    """
    رفع ملف أسئلة واجب تأسيس (Word .docx أو نصي .txt).

    POST multipart:
      file:    الملف
      lesson:  معرّف الدرس
      section: معرّف الحصة/العنوان الفرعي (اختياري — للربط بدرس فرعي)
      mode:    preview | commit
    """

    permission_classes = [IsTeacherOrAdmin]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        lesson_id = request.data.get("lesson")
        lesson = (
            Lesson.objects.filter(id=lesson_id).select_related("subject").first()
            if lesson_id
            else None
        )
        if not lesson:
            return Response(
                {"detail": "الدرس غير موجود"}, status=status.HTTP_400_BAD_REQUEST
            )
        assert_teacher_can_manage_subject(request.user, lesson.subject_id)

        section_id = request.data.get("section")
        section = None
        if section_id not in (None, ""):
            from catalog.models import LessonSection

            section = LessonSection.objects.filter(
                id=section_id, lesson_id=lesson.id
            ).first()
            if not section:
                return Response(
                    {"detail": "العنوان الفرعي لا ينتمي لهذا الدرس"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        hw_sub_id = request.data.get("homework_sub_lesson")
        hw_sub = None
        if hw_sub_id not in (None, ""):
            hw_sub = HomeworkSubLesson.objects.filter(
                id=hw_sub_id, lesson_id=lesson.id
            ).first()
            if not hw_sub:
                return Response(
                    {"detail": "عنوان الواجب لا ينتمي لهذا الدرس"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response(
                {"detail": "ارفع ملف Word (.docx) أو ملف نصي (.txt)"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if uploaded.size > IMPORT_MAX_FILE_BYTES:
            return Response(
                {"detail": "حجم الملف أكبر من 5MB"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            questions, errors = parse_upload(uploaded)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        summary = {
            "total": len(questions) + len(errors),
            "ready": sum(1 for q in questions if not q["needs_review"]),
            "needs_review": sum(1 for q in questions if q["needs_review"]),
            "rejected": len(errors),
        }

        mode = (request.data.get("mode") or "preview").strip().lower()
        if mode != "commit":
            return Response(
                {
                    "mode": "preview",
                    "summary": summary,
                    "questions": questions,
                    "errors": errors,
                }
            )

        if not questions:
            return Response(
                {"detail": "لا توجد أسئلة صالحة في الملف", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        start_order = _next_question_order(
            HomeworkQuestion,
            lesson_id=lesson.id,
            section_id=section.id if section else None,
            homework_sub_lesson_id=hw_sub.id if hw_sub else "none",
        )
        created = HomeworkQuestion.objects.bulk_create(
            [
                HomeworkQuestion(
                    subject_id=lesson.subject_id,
                    lesson=lesson,
                    section=section,
                    homework_sub_lesson=hw_sub,
                    created_by=request.user,
                    group=None,
                    order_number=start_order + i,
                    text=q["text"],
                    options=q["options"],
                    correct_answer=q["correct_answer"],
                    difficulty=q["difficulty"],
                    explanation=q["explanation"],
                    video_bunny_id=q["video_bunny_id"],
                    needs_review=q["needs_review"],
                    review_notes=q["review_notes"],
                )
                for i, q in enumerate(questions)
            ]
        )
        return Response(
            {
                "mode": "commit",
                "summary": summary,
                "created": len(created),
                "errors": errors,
            },
            status=status.HTTP_201_CREATED,
        )


class StudentHomeworkView(APIView):
    """Global lesson homework library (Task 16) — same for all groups/teachers."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        lesson_id = request.query_params.get("lesson")
        section_id = request.query_params.get("section")
        hw_sub_id = request.query_params.get("homework_sub_lesson")

        qs = HomeworkQuestion.objects.filter(needs_review=False).select_related(
            "lesson", "section"
        )

        if hw_sub_id:
            qs = qs.filter(homework_sub_lesson_id=hw_sub_id)
        elif section_id:
            qs = qs.filter(section_id=section_id)
        elif lesson_id:
            qs = qs.filter(lesson_id=lesson_id)
        else:
            return Response(
                {"detail": "أرسل lesson أو homework_sub_lesson"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Free accounts: the first lesson's homework is complete. Later lessons stay closed.
        if not user_has_full_content_access(user):
            lesson = None
            if hw_sub_id:
                row = (
                    HomeworkSubLesson.objects.filter(id=hw_sub_id)
                    .select_related("lesson")
                    .first()
                )
                if row:
                    lesson = row.lesson
            elif section_id:
                from catalog.models import LessonSection

                sec = (
                    LessonSection.objects.filter(id=section_id)
                    .select_related("lesson")
                    .first()
                )
                if sec:
                    lesson = sec.lesson
            elif lesson_id:
                lesson = Lesson.objects.filter(id=lesson_id).first()
            if not lesson or not lesson_is_free_preview(lesson):
                return Response([])

        questions = list(qs.order_by("order_number", "id"))
        rows = HomeworkPublicSerializer(questions, many=True).data
        if getattr(user, "is_student", False) and rows:
            by_id = {q.id: q for q in questions}
            saved = {
                row.question_id: row
                for row in StudentPracticeAnswer.objects.filter(
                    student=user,
                    kind=StudentPracticeAnswer.Kind.HOMEWORK,
                    question_id__in=list(by_id),
                )
            }
            for item in rows:
                hit = saved.get(item["id"])
                question = by_id.get(item["id"])
                item["practice"] = (
                    {
                        "selected_answer": hit.selected_answer,
                        "is_correct": hit.is_correct,
                        "correct_answer": question.correct_answer if question else "",
                        "explanation": (question.explanation or "") if question else "",
                    }
                    if hit
                    else None
                )
        return Response(rows)


def _student_group_ids(user):
    return list(
        GroupStudent.objects.filter(student=user).values_list("group_id", flat=True)
    )


def _student_question_bank(user, subject_id=None, subject_ids=None):
    """
    تجميعات: بنك عام لكل طلاب المادة — أسئلة كل المدرسين تظهر للجميع.
    (عكس تأسيس/الواجب المقيد بمجموعات المدرس.)
    """
    group_ids = _student_group_ids(user)
    ids = []
    if subject_ids:
        ids = [int(x) for x in subject_ids if str(x).isdigit() or isinstance(x, int)]
    elif subject_id:
        ids = [int(subject_id)]
    # Imported-but-unreviewed questions are hidden from students.
    qs = CollectionQuestion.objects.filter(needs_review=False)
    if ids:
        qs = qs.filter(subject_id__in=ids)
    return qs, group_ids, ids


def _pick(pool, n):
    pool = list(pool)
    random.shuffle(pool)
    return pool[:n]


def _question_fingerprint(question):
    """Same stem + image + choices = the same question, even with a different id."""
    text = " ".join((getattr(question, "text", "") or "").split())
    image = (getattr(question, "text_image", "") or "").strip()
    parts = []
    for opt in getattr(question, "options", None) or []:
        if isinstance(opt, dict):
            parts.append(" ".join(str(opt.get("text") or "").split()))
        else:
            parts.append(" ".join(str(opt).split()))
    return "\n".join([text, image, *parts])


def _collapse_repeat_questions(questions, bank=None):
    """
    One attempt must not contain the same question twice.
    Identical imported copies (different ids, same text) count as one question.
    When `bank` is set, refill up to the original count from questions not yet used.
    """
    target = len(questions)
    seen_ids = set()
    seen_fp = set()
    unique = []

    def take(question):
        qid = getattr(question, "id", None)
        if question is None or qid in seen_ids:
            return False
        fp = _question_fingerprint(question)
        if fp in seen_fp:
            return False
        seen_ids.add(qid)
        seen_fp.add(fp)
        unique.append(question)
        return True

    for question in questions:
        take(question)

    if bank is not None and len(unique) < target:
        extra = bank.exclude(id__in=seen_ids) if seen_ids else bank
        for question in extra.order_by("id").iterator(chunk_size=200):
            if len(unique) >= target:
                break
            take(question)
    return unique


# Student difficulty presets → mix of easy/medium/hard question ratios.
# Medium totals 110 as specified by product; weights are normalized when picking.
DIFFICULTY_MIXES = {
    "easy": {"easy": 60, "medium": 35, "hard": 5},
    "medium": {"easy": 40, "medium": 60, "hard": 10},
    "advanced": {"easy": 25, "medium": 55, "hard": 20},
    "challenge": {"easy": 10, "medium": 40, "hard": 50},
}


def _pick_mixed(bank_qs, n, mix_key):
    """
    Draw ~n questions following DIFFICULTY_MIXES ratios.
    Falls back to other difficulties if a bucket runs short.
    Loads the bank once (not three difficulty queries).
    """
    raw = DIFFICULTY_MIXES.get(mix_key) or DIFFICULTY_MIXES["medium"]
    total_w = sum(raw.values()) or 1
    weights = {k: v / total_w for k, v in raw.items()}

    pools = {"easy": [], "medium": [], "hard": []}
    for q in bank_qs:
        if q.difficulty in pools:
            pools[q.difficulty].append(q)
    for key in pools:
        random.shuffle(pools[key])

    available = sum(len(v) for v in pools.values())
    if n is None or n > available:
        n = available
    if n < 1:
        return []

    # Allocate counts; fix rounding so sum == n
    alloc = {k: int(n * weights[k]) for k in ("easy", "medium", "hard")}
    while sum(alloc.values()) < n:
        order = sorted(weights.keys(), key=lambda k: -weights[k])
        grew = False
        for k in order:
            if pools[k] and alloc[k] < len(pools[k]):
                alloc[k] += 1
                grew = True
                break
        if not grew:
            # no room left in preferred buckets — fill any remaining below
            for k in order:
                if pools[k]:
                    alloc[k] += 1
                    grew = True
                    break
            if not grew:
                break
    while sum(alloc.values()) > n:
        order = sorted(weights.keys(), key=lambda k: weights[k])
        for k in order:
            if alloc[k] > 0:
                alloc[k] -= 1
                break

    picked = []
    leftover = []
    for diff in ("easy", "medium", "hard"):
        need = alloc[diff]
        bucket = pools[diff]
        take = bucket[:need]
        picked.extend(take)
        leftover.extend(bucket[need:])

    if len(picked) < n and leftover:
        random.shuffle(leftover)
        picked.extend(leftover[: n - len(picked)])

    random.shuffle(picked)
    return picked[:n]


def _seen_question_ids(user, subject_ids):
    """Collection question IDs this student has faced before in these subjects."""
    ids = list(subject_ids or [])
    qs = ExamAnswer.objects.filter(exam__student=user)
    if ids:
        qs = qs.filter(exam__subject_id__in=ids)
    return set(qs.values_list("question_id", flat=True))


class StartSimulatorView(APIView):
    """
    Personal simulator from تجميعات bank.

    Body:
      subject OR subjects[] (one or more),
      lessons[],
      years[] OR year (ignored — questions come from all years),
      count (used by personal simulator),
      take_all (true = كل أسئلة المستويات المختارة — للتجميعات),
      level (easy|medium|hard|all) OR levels[] (one or more of easy/medium/hard),
      review_mode (immediate|final),
      question_pool (any|new|seen),
      time_limit_minutes (null/0 = open, else minutes)
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        raw_subjects = request.data.get("subjects")
        subject_ids = []
        if isinstance(raw_subjects, list) and raw_subjects:
            for x in raw_subjects:
                try:
                    subject_ids.append(int(x))
                except (TypeError, ValueError):
                    continue
        elif request.data.get("subject"):
            try:
                subject_ids = [int(request.data.get("subject"))]
            except (TypeError, ValueError):
                subject_ids = []

        lesson_ids = request.data.get("lessons") or []
        try:
            lesson_ids = [int(x) for x in lesson_ids]
        except (TypeError, ValueError):
            return Response(
                {"detail": "قائمة الدروس غير صالحة"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Year filter removed: ignore legacy years/year from old clients.

        raw_tiers = request.data.get("tiers") or request.data.get("teacher_tiers")
        tiers = []
        if isinstance(raw_tiers, list):
            tiers = [x for x in raw_tiers if x in ("gold", "silver", "bronze")]
        elif isinstance(raw_tiers, str) and raw_tiers in ("gold", "silver", "bronze"):
            tiers = [raw_tiers]

        take_all = bool(request.data.get("take_all"))
        count_mode = (request.data.get("count_mode") or "").strip()
        if take_all or count_mode in ("all", "take_all"):
            count_mode = "all"
            take_all = True
        elif count_mode in ("per_subject", "full", "by_subject"):
            count_mode = "per_subject"
            take_all = False
        else:
            count_mode = "fixed"
        try:
            count = int(request.data.get("count", 22))
        except (TypeError, ValueError):
            count = 22
        if count < 1:
            count = 1
        level = request.data.get("level", "medium")
        raw_levels = request.data.get("levels")
        levels = None
        if isinstance(raw_levels, list):
            levels = [x for x in raw_levels if x in ("easy", "medium", "hard")]
            if not levels:
                levels = None
        # New student presets: easy | medium | advanced | challenge (ratio mixes)
        mix_key = (request.data.get("difficulty_mix") or "").strip()
        if mix_key not in DIFFICULTY_MIXES:
            # legacy: single level easy/medium/hard maps to same-named mix when present
            if level in DIFFICULTY_MIXES and not levels:
                mix_key = level
            else:
                mix_key = None
        review_mode = request.data.get("review_mode", Exam.ReviewMode.FINAL)
        if review_mode not in (Exam.ReviewMode.IMMEDIATE, Exam.ReviewMode.FINAL):
            review_mode = Exam.ReviewMode.FINAL
        question_pool = request.data.get("question_pool", "any")
        raw_limit = request.data.get("time_limit_minutes", None)
        try:
            time_limit = int(raw_limit) if raw_limit not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            time_limit = None
        if time_limit is not None and time_limit < 1:
            time_limit = None

        if not subject_ids:
            return Response(
                {"detail": "اختر مادة واحدةً على الأقل"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not lesson_ids:
            return Response(
                {"detail": "اختر درساً واحداً على الأقل"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Lessons must belong to the selected subjects.
        valid_lessons = set(
            Lesson.objects.filter(
                id__in=lesson_ids, subject_id__in=subject_ids, is_archived=False
            ).values_list("id", flat=True)
        )
        if set(lesson_ids) - valid_lessons:
            return Response(
                {"detail": "بعض الدروس لا تنتمي للمواد المختارة"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Gold: only taken lessons; Silver: all lessons (Task 12 / 9.2b).
        from core.plans import is_gold_student, is_silver_student
        from core.time_rules import eligible_lesson_ids_for_simulator

        if (
            getattr(user, "is_student", False)
            and is_gold_student(user)
            and not is_silver_student(user)
        ):
            eligible = eligible_lesson_ids_for_simulator(user, subject_ids)
            if eligible is not None and set(lesson_ids) - set(eligible):
                return Response(
                    {"detail": "المحاكي الذهبي يقتصر على الدروس التي دُرست في جدول مجموعتك"},
                    status=status.HTTP_403_FORBIDDEN,
                )

        # Optional sub-lesson narrowing; 0 = questions directly under the main lesson.
        raw_subs = request.data.get("sub_lessons") or []
        if not isinstance(raw_subs, list):
            raw_subs = [raw_subs]
        try:
            sub_ids = list(dict.fromkeys(int(x) for x in raw_subs))
        except (TypeError, ValueError):
            return Response(
                {"detail": "قائمة الدروس الفرعية غير صالحة"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        real_sub_ids = [s for s in sub_ids if s > 0]
        if real_sub_ids:
            valid_subs = set(
                CollectionSubLesson.objects.filter(
                    id__in=real_sub_ids, lesson_id__in=lesson_ids
                ).values_list("id", flat=True)
            )
            if set(real_sub_ids) - valid_subs:
                return Response(
                    {"detail": "بعض الدروس الفرعية لا تنتمي للدروس المختارة"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        bank, group_ids, _ = _student_question_bank(user, subject_ids=subject_ids)
        bank = bank.filter(lesson_id__in=lesson_ids)
        if sub_ids:
            sub_q = Q(sub_lesson_id__in=real_sub_ids)
            if 0 in sub_ids:
                sub_q |= Q(sub_lesson__isnull=True)
            bank = bank.filter(sub_q)
        if tiers:
            bank = bank.filter(teacher_tier__in=tiers)

        # Legacy multi-select of raw difficulties (teacher tools / old clients)
        if levels and not mix_key:
            bank = bank.filter(difficulty__in=levels)
            preset = levels[0] if len(levels) == 1 else ""
        elif mix_key:
            preset = mix_key if mix_key in ("easy", "medium", "hard") else ""
            # Keep full bank; ratios applied at pick time.
        elif level and level != "all" and level in ("easy", "medium", "hard"):
            bank = bank.filter(difficulty=level)
            preset = level
        else:
            preset = ""

        seen_ids = _seen_question_ids(user, subject_ids)
        if question_pool == "new":
            bank = bank.exclude(id__in=seen_ids)
        elif question_pool == "seen":
            bank = bank.filter(id__in=seen_ids)

        # Explicit mode=collection → تجميعات practice (sections of 50 — Task 21).
        # take_all alone stays simulator ("كل الأسئلة المختارة" on the setup page).
        mode = (request.data.get("mode") or "").strip()
        is_collection = mode == "collection"
        exam_type_early = Exam.Type.COLLECTION if is_collection else Exam.Type.SIMULATOR
        open_exam = matching_open_exam(user, exam_type_early, lesson_ids)
        if open_exam and is_collection:
            # A previous attempt on this lesson may be the full bank. Resume
            # only when it is the same gold/easy (or other) slice they asked for.
            wanted = set(bank.values_list("id", flat=True))
            have = set(open_exam.answers.values_list("question_id", flat=True))
            if have != wanted:
                open_exam = None
        if open_exam:
            open_exam.resolve_break_on_load()
            return Response(_exam_payload(open_exam), status=200)

        free = not user_has_full_content_access(user)
        shortfall_notes = []
        if free:
            # First lesson only, and that lesson is complete (no 10-question cap).
            preview_ids = {
                row.id
                for row in Lesson.objects.filter(id__in=lesson_ids, is_archived=False)
                if lesson_is_free_preview(row)
            }
            if set(lesson_ids) - preview_ids:
                return Response(
                    {
                        "detail": "المعاينة المجانية متاحة للحصة الأولى فقط. تواصل مع الإدارة للتفعيل."
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )
        if is_collection:
            # Stable lesson order so sections Q1–50, Q51–100 stay continuous.
            questions = list(bank.order_by("order_number", "id"))
        else:
            # Task 23: split counts across subjects (weighting inside lessons → Task 24).
            from assessments.simulator_alloc import (
                allocate_by_ratio,
                allocate_fixed,
                subject_ratio_key,
            )

            subj_rows = {
                s.id: s for s in Subject.objects.filter(id__in=subject_ids)
            }
            sid_keys = [
                (sid, subject_ratio_key(subj_rows.get(sid))) for sid in subject_ids
            ]

            if count_mode == "all":
                targets = {sid: None for sid, _ in sid_keys}
            elif count_mode == "per_subject":
                key_alloc = allocate_fixed([k for _, k in sid_keys if k])
                targets = {
                    sid: (key_alloc.get(k, 0) if k else 0) for sid, k in sid_keys
                }
            else:
                keys = [k for _, k in sid_keys if k]
                if len(keys) == len(sid_keys) and keys:
                    key_alloc = allocate_by_ratio(keys, count)
                    targets = {sid: key_alloc.get(k, 0) for sid, k in sid_keys}
                else:
                    n_subj = max(1, len(sid_keys))
                    base, rem = divmod(count, n_subj)
                    targets = {
                        sid: base + (1 if i < rem else 0)
                        for i, (sid, _) in enumerate(sid_keys)
                    }

            # Task 24: weight later lessons more (per subject), then interleave.
            from assessments.simulator_pick import (
                interleave_subjects,
                pick_weighted_for_subject,
            )

            by_subject = {}
            for sid, _k in sid_keys:
                sub_bank = bank.filter(subject_id=sid)
                want = targets.get(sid)
                avail = sub_bank.count()
                if want is None:
                    take_n = avail
                else:
                    take_n = min(int(want), avail)
                    if int(want) > avail >= 0 and int(want) > 0:
                        name = getattr(subj_rows.get(sid), "name", "") or str(sid)
                        shortfall_notes.append(
                            f"{name}: المتاح {avail} من {want}"
                        )
                if take_n < 1:
                    continue

                # Eligible lessons for this subject in course order.
                lesson_order = list(
                    Lesson.objects.filter(
                        id__in=lesson_ids, subject_id=sid, is_archived=False
                    )
                    .order_by("order_number", "id")
                    .values_list("id", flat=True)
                )
                # Difficulty mix: pre-draw a mixed candidate pool, then weight lessons.
                if mix_key:
                    mixed = _pick_mixed(
                        sub_bank, max(take_n, min(avail, take_n * 3)), mix_key
                    )
                    by_lesson = {lid: [] for lid in lesson_order}
                    for q in mixed:
                        if q.lesson_id in by_lesson:
                            by_lesson[q.lesson_id].append(q)
                    pools = [by_lesson[lid] for lid in lesson_order]
                else:
                    pools = [
                        list(sub_bank.filter(lesson_id=lid)) for lid in lesson_order
                    ]
                picked = pick_weighted_for_subject(pools, take_n)
                by_subject[sid] = picked
            questions = interleave_subjects(by_subject)

        if questions:
            # Collections stay in lesson order; simulators refill so the count holds.
            questions = _collapse_repeat_questions(
                questions, None if is_collection else bank
            )

        if not questions:
            if question_pool == "new":
                detail = "لا توجد أسئلة جديدة لم ترَها من قبل بهذه الإعدادات"
            elif question_pool == "seen":
                detail = "لا توجد أسئلة سابقة (مكررة) بهذه الإعدادات — جرّب «أسئلة جديدة» أو «الكل»"
            elif tiers:
                detail = "لا توجد أسئلة بهذا الترشيح/الترشيحات بهذه الإعدادات"
            else:
                detail = "لا توجد أسئلة متاحة بهذه الإعدادات في بنك التجميعات"
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)

        title_override = (request.data.get("title") or "").strip()[:200]
        mix_labels = {
            "easy": "سهل",
            "medium": "متوسط",
            "advanced": "متقدم",
            "challenge": "تحدي",
        }
        if not title_override:
            if take_all and len(lesson_ids) == 1:
                lesson_row = (
                    Lesson.objects.filter(id=lesson_ids[0])
                    .select_related("subject")
                    .first()
                )
                if lesson_row:
                    title_override = (
                        f"تجميعات {lesson_row.subject.name} ( {lesson_row.title} )"
                    )
                    if real_sub_ids and 0 not in sub_ids:
                        sub_titles = list(
                            CollectionSubLesson.objects.filter(id__in=real_sub_ids)
                            .order_by("order_number", "id")
                            .values_list("title", flat=True)
                        )
                        if sub_titles:
                            title_override = f"{title_override} › {'، '.join(sub_titles)}"[:200]
            elif len(subject_ids) > 1:
                title_override = "محاكي شخصي — عدة مواد"
            else:
                subj_name = (
                    Subject.objects.filter(id=subject_ids[0])
                    .values_list("name", flat=True)
                    .first()
                    or ""
                )
                title_override = f"محاكي شخصي — {subj_name}".strip(" —")
        if mix_key and mix_key in mix_labels and title_override:
            title_override = f"{title_override} · {mix_labels[mix_key]}"[:200]

        # Store mix name when it fits the CharField (advanced/challenge need blank or expanded)
        store_preset = preset
        if mix_key in ("easy", "medium", "hard"):
            store_preset = mix_key
        elif mix_key in ("advanced", "challenge"):
            store_preset = ""

        exam_type = Exam.Type.COLLECTION if is_collection else Exam.Type.SIMULATOR

        exam = Exam.objects.create(
            student=user,
            subject_id=subject_ids[0],
            group_id=group_ids[0] if group_ids else None,
            exam_type=exam_type,
            difficulty_preset=store_preset,
            review_mode=review_mode,
            question_count=len(questions),
            is_free_attempt=free,
            time_limit_minutes=time_limit,
            title_override=title_override,
        )
        ExamLesson.objects.bulk_create(
            [ExamLesson(exam=exam, lesson_id=lid) for lid in lesson_ids],
            ignore_conflicts=True,
        )
        ExamAnswer.objects.bulk_create(
            [
                ExamAnswer(exam=exam, question=q, order=i)
                for i, q in enumerate(questions)
            ]
        )

        return Response(_exam_payload(exam), status=201)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def simulator_options(request):
    """
    Lessons + distinct question years for simulator / collections setup.
    Query: ?subjects=1&subjects=2  (or subjects=1,2)
    Optional: ?lessons=3&lessons=4 — narrow years/stats to those lessons.
    """
    from django.db.models import Count

    raw = request.query_params.getlist("subjects")
    if len(raw) == 1 and "," in raw[0]:
        raw = [x.strip() for x in raw[0].split(",") if x.strip()]
    subject_ids = []
    for x in raw:
        try:
            subject_ids.append(int(x))
        except (TypeError, ValueError):
            continue
    if not subject_ids:
        single = request.query_params.get("subject")
        if single:
            try:
                subject_ids = [int(single)]
            except (TypeError, ValueError):
                subject_ids = []
    if not subject_ids:
        return Response(
            {"detail": "subjects مطلوب"}, status=status.HTTP_400_BAD_REQUEST
        )

    raw_lessons = request.query_params.getlist("lessons")
    if len(raw_lessons) == 1 and "," in raw_lessons[0]:
        raw_lessons = [x.strip() for x in raw_lessons[0].split(",") if x.strip()]
    lesson_ids = []
    for x in raw_lessons:
        try:
            lesson_ids.append(int(x))
        except (TypeError, ValueError):
            continue

    from core.plans import is_gold_student, is_silver_student
    from core.time_rules import eligible_lesson_ids_for_simulator

    lessons_qs = Lesson.objects.filter(
        subject_id__in=subject_ids, is_archived=False
    ).select_related("subject")
    user = request.user
    eligible = None
    eligible_set = None
    if getattr(user, "is_student", False) and is_gold_student(user) and not is_silver_student(user):
        eligible = eligible_lesson_ids_for_simulator(user, subject_ids)
        if eligible is not None:
            eligible_set = set(eligible)
    # Task 23: return ALL lessons; mark ineligible (Gold) so UI can show them locked.
    lessons = list(
        lessons_qs.order_by("subject_id", "order_number", "id").values(
            "id", "title", "order_number", "subject_id", "subject__name"
        )
    )
    bank = CollectionQuestion.objects.filter(
        subject_id__in=subject_ids, needs_review=False
    )
    if eligible_set is not None:
        bank = bank.filter(lesson_id__in=eligible_set or [-1])
    if lesson_ids:
        bank = bank.filter(lesson_id__in=lesson_ids)

    years = list(
        bank.exclude(question_year="")
        .values_list("question_year", flat=True)
        .distinct()
    )

    # Prefer numeric-looking years sorted desc, then other labels.
    def year_key(y):
        s = str(y).strip()
        digits = "".join(ch for ch in s if ch.isdigit())
        return (-int(digits) if digits else 0, s)

    years = sorted(set(years), key=year_key)

    # Per-year difficulty counts (for collections filters).
    year_stats = {}
    for row in (
        bank.exclude(question_year="")
        .values("question_year", "difficulty")
        .annotate(count=Count("id"))
    ):
        y = row["question_year"]
        bucket = year_stats.setdefault(
            y, {"year": y, "easy": 0, "medium": 0, "hard": 0, "total": 0}
        )
        diff = row["difficulty"]
        if diff in ("easy", "medium", "hard"):
            bucket[diff] = row["count"]
            bucket["total"] += row["count"]

    year_stats_list = sorted(year_stats.values(), key=lambda r: year_key(r["year"]))

    tier_order = {"gold": 0, "silver": 1, "bronze": 2}
    tier_labels = dict(CollectionQuestion.TeacherTier.choices)
    tier_stats = {}
    for row in bank.exclude(teacher_tier="").values("teacher_tier", "difficulty").annotate(
        count=Count("id")
    ):
        t = row["teacher_tier"]
        bucket = tier_stats.setdefault(
            t,
            {
                "tier": t,
                "label": tier_labels.get(t, t),
                "easy": 0,
                "medium": 0,
                "hard": 0,
                "total": 0,
            },
        )
        diff = row["difficulty"]
        if diff in ("easy", "medium", "hard"):
            bucket[diff] = row["count"]
            bucket["total"] += row["count"]
    tier_stats_list = sorted(tier_stats.values(), key=lambda r: tier_order.get(r["tier"], 9))

    filter_breakdown = [
        {
            "question_year": row["question_year"] or "",
            "teacher_tier": row["teacher_tier"] or "",
            "difficulty": row["difficulty"],
            "sub_lesson": row["sub_lesson_id"],
            "count": row["count"],
        }
        for row in bank.values(
            "question_year", "teacher_tier", "difficulty", "sub_lesson_id"
        ).annotate(count=Count("id"))
    ]

    sub_lessons = []
    if lesson_ids:
        sub_lessons = [
            {
                "id": s.id,
                "lesson": s.lesson_id,
                "title": s.title,
                "order_number": s.order_number,
                "question_count": s._question_count,
            }
            for s in CollectionSubLesson.objects.filter(lesson_id__in=lesson_ids)
            .annotate(
                _question_count=Count(
                    "questions", filter=Q(questions__needs_review=False), distinct=True
                )
            )
            .order_by("lesson_id", "order_number", "id")
        ]

    available_count = bank.count()
    return Response(
        {
            "subjects": subject_ids,
            "lessons": [
                {
                    "id": row["id"],
                    "title": row["title"],
                    "order_number": row["order_number"],
                    "subject": row["subject_id"],
                    "subject_name": row["subject__name"],
                    "eligible": True
                    if eligible_set is None
                    else row["id"] in eligible_set,
                }
                for row in lessons
            ],
            "available_count": available_count,
            "plan_locks_lessons": eligible_set is not None,
            "years": years,
            "year_stats": year_stats_list,
            "teacher_tiers": [r["tier"] for r in tier_stats_list],
            "tier_stats": tier_stats_list,
            "filter_breakdown": filter_breakdown,
            "sub_lessons": sub_lessons,
        }
    )


class StartTeacherTestView(APIView):
    """
    Start a student attempt of a named teacher test (from تجميعات questions).

    Body: { "teacher_test": <id> }
    Legacy random mode still accepted: subject + count + preset + optional lesson.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request):
        from core.plans import assert_gold_feature, is_silver_student

        user = request.user
        if getattr(user, "is_student", False) and is_silver_student(user):
            assert_gold_feature(user, "اختبارات المدرسين")
        teacher_test_id = request.data.get("teacher_test")

        if teacher_test_id:
            return self._start_named(request, user, teacher_test_id)
        return self._start_legacy_random(request, user)

    def _start_named(self, request, user, teacher_test_id):
        tt = (
            TeacherTest.objects.filter(id=teacher_test_id, is_published=True)
            .prefetch_related("items__question", "lesson_links")
            .first()
        )
        if not tt:
            return Response(
                {"detail": "الاختبار غير موجود أو غير منشور"},
                status=status.HTTP_404_NOT_FOUND,
            )

        from django.utils import timezone as dj_tz

        now = dj_tz.now()
        if tt.opens_at and now < tt.opens_at:
            return Response(
                {"detail": "الاختبار لم يُفتح بعد"},
                status=status.HTTP_403_FORBIDDEN,
            )
        if tt.closes_at and now > tt.closes_at:
            return Response(
                {"detail": "انتهت فترة فتح الاختبار"},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Assigned groups only — empty assignment is not open-to-all
        group_ids = _student_group_ids(user)
        assigned = list(tt.groups.values_list("id", flat=True))
        if not assigned or not set(group_ids).intersection(assigned):
            return Response(
                {"detail": "هذا الاختبار ليس لمجموعتك"},
                status=status.HTTP_403_FORBIDDEN,
            )

        existing = (
            Exam.objects.filter(
                student=user,
                teacher_test=tt,
                status=Exam.Status.IN_PROGRESS,
            )
            .order_by("-started_at")
            .first()
        )
        if existing and not expire_exam_if_needed(existing):
            existing.resolve_break_on_load()
            return Response(_exam_payload(existing), status=200)

        # Critical #10: one finished attempt locks the named teacher test.
        prior_done = (
            Exam.objects.filter(
                student=user,
                teacher_test=tt,
                status__in=[Exam.Status.FINISHED, Exam.Status.AUTO_SUBMITTED],
            )
            .order_by("-finished_at", "-id")
            .first()
        )
        if prior_done:
            return Response(
                {
                    "detail": "أنهيت هذا الاختبار مسبقاً — يمكنك مراجعته من الاختبارات السابقة",
                    "my_exam_id": prior_done.id,
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        items = list(tt.items.select_related("question").order_by("order"))
        questions = _collapse_repeat_questions([it.question for it in items])
        if not questions:
            return Response(
                {"detail": "لا توجد أسئلة في هذا الاختبار"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        free = not user_has_full_content_access(user)
        if free:
            questions = questions[: free_question_limit()]

        # Duration: whole-exam minutes, or per-question (handled in runner)
        time_limit = None
        if tt.duration_mode == TeacherTest.DurationMode.WHOLE:
            time_limit = int(tt.duration_value or 60)
            if tt.closes_at:
                remain = int((tt.closes_at - now).total_seconds() // 60)
                if remain > 0:
                    time_limit = min(time_limit, remain)
                else:
                    return Response(
                        {"detail": "انتهت فترة فتح الاختبار"},
                        status=status.HTTP_403_FORBIDDEN,
                    )
        elif tt.closes_at and now > tt.closes_at:
            return Response(
                {"detail": "انتهت فترة فتح الاختبار"},
                status=status.HTTP_403_FORBIDDEN,
            )

        exam = Exam.objects.create(
            student=user,
            subject_id=tt.subject_id,
            group_id=group_ids[0] if group_ids else None,
            exam_type=Exam.Type.TEACHER,
            review_mode=tt.review_mode,
            question_count=len(questions),
            is_free_attempt=free,
            title_override=tt.name,
            teacher_test=tt,
            time_limit_minutes=time_limit,
        )
        for link in tt.lesson_links.all():
            ExamLesson.objects.get_or_create(exam=exam, lesson_id=link.lesson_id)
        for i, q in enumerate(questions):
            ExamAnswer.objects.create(exam=exam, question=q, order=i)

        exam = Exam.objects.select_related("subject", "teacher_test").get(id=exam.id)
        return Response(_exam_payload(exam), status=201)

    def _start_legacy_random(self, request, user):
        subject_id = request.data.get("subject")
        lesson_id = request.data.get("lesson")
        count = int(request.data.get("count", 20))
        preset = request.data.get("preset", "medium")
        review_mode = request.data.get("review_mode", "immediate")

        base, group_ids, _ = _student_question_bank(user, subject_id=subject_id)
        if lesson_id:
            base = base.filter(lesson_id=lesson_id)

        free = not user_has_full_content_access(user)
        if free:
            first = (
                Lesson.objects.filter(subject_id=subject_id, is_archived=False)
                .order_by("order_number", "id")
                .first()
            )
            if first:
                if lesson_id and int(lesson_id) != first.id:
                    return Response(
                        {
                            "detail": "المعاينة المجانية متاحة لأول درس فقط. تواصل مع الإدارة للتفعيل."
                        },
                        status=status.HTTP_403_FORBIDDEN,
                    )
                base = base.filter(lesson_id=first.id)
            count = min(count, free_question_limit())

        ratios = PRESET_RATIOS.get(preset, PRESET_RATIOS["medium"])
        buckets = ("easy", "medium", "hard")
        chosen = []
        for level, ratio in zip(buckets, ratios):
            n = round(count * ratio)
            chosen += _pick(base.filter(difficulty=level), n)
        if len(chosen) < count:
            remaining = base.exclude(id__in=[q.id for q in chosen])
            chosen += _pick(remaining, count - len(chosen))
        chosen = _collapse_repeat_questions(chosen[:count], base)

        if not chosen:
            return Response(
                {"detail": "لا توجد أسئلة كافية في بنك التجميعات"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        exam = Exam.objects.create(
            student=user,
            subject_id=subject_id,
            group_id=group_ids[0] if group_ids else None,
            exam_type=Exam.Type.TEACHER,
            difficulty_preset=preset,
            review_mode=review_mode,
            question_count=len(chosen),
            is_free_attempt=free,
        )
        if lesson_id:
            ExamLesson.objects.get_or_create(exam=exam, lesson_id=lesson_id)
        random.shuffle(chosen)
        for i, q in enumerate(chosen):
            ExamAnswer.objects.create(exam=exam, question=q, order=i)

        return Response(_exam_payload(exam), status=201)


class TeacherTestViewSet(viewsets.ViewSet):
    """
    Named teacher tests built from the global تجميعات bank.

    Teachers/admins: create, list own, delete, browse full question bank.
    Students: list published tests for a subject.
    """

    permission_classes = [IsAuthenticated]

    def list(self, request):
        from core.plans import is_silver_student

        subject_id = request.query_params.get("subject")
        user = request.user
        # Silver: teacher tests are Gold-only
        if getattr(user, "is_student", False) and is_silver_student(user):
            from core.plans import assert_gold_feature

            assert_gold_feature(user, "اختبارات المدرسين")
        qs = TeacherTest.objects.select_related("created_by", "subject").prefetch_related(
            "groups"
        )
        if subject_id:
            qs = qs.filter(subject_id=subject_id)
        if user.is_admin_role:
            pass
        elif user.is_teacher:
            # Medium #32: only this teacher's subjects (not every published test).
            qs = qs.filter(
                Q(created_by=user) | Q(is_published=True),
                subject_id__in=teacher_subject_ids(user),
            )
        else:
            # Students: published tests assigned to their groups only (no "all groups" default)
            from django.utils import timezone as dj_tz

            qs = qs.filter(is_published=True)
            gids = _student_group_ids(user)
            if not gids:
                qs = qs.none()
            else:
                qs = qs.filter(groups__id__in=gids).distinct()
            now = dj_tz.now()
            tt_list = list(qs.order_by("-created_at", "-id"))
            done_by_tt = {}
            if tt_list:
                for attempt in (
                    Exam.objects.filter(
                        student=user,
                        teacher_test_id__in=[tt.id for tt in tt_list],
                        status__in=[
                            Exam.Status.FINISHED,
                            Exam.Status.AUTO_SUBMITTED,
                        ],
                    )
                    .annotate(
                        _correct=Count(
                            "answers", filter=Q(answers__is_correct=True)
                        )
                    )
                    .order_by("teacher_test_id", "-finished_at", "-id")
                ):
                    # First row per teacher_test wins (latest finished).
                    done_by_tt.setdefault(attempt.teacher_test_id, attempt)
            rows = []
            for tt in tt_list:
                data = TeacherTestSerializer(tt).data
                attempt = done_by_tt.get(tt.id)
                if attempt:
                    data["status"] = "solved"
                    data["solved"] = True
                    data["is_upcoming"] = False
                    data["my_exam_id"] = attempt.id
                    data["my_score"] = getattr(attempt, "_correct", None)
                    if data["my_score"] is None:
                        data["my_score"] = attempt.answers.filter(
                            is_correct=True
                        ).count()
                    data["max_score"] = attempt.question_count or tt.items.count()
                elif tt.opens_at and now < tt.opens_at:
                    data["status"] = "upcoming"
                    data["is_upcoming"] = True
                elif tt.closes_at and now > tt.closes_at:
                    data["status"] = "closed"
                    data["is_upcoming"] = False
                else:
                    data["status"] = "available"
                    data["is_upcoming"] = False
                rows.append(data)
            return Response(rows)
        return Response(TeacherTestSerializer(qs.order_by("-created_at", "-id"), many=True).data)

    def _get_owned_test(self, request, pk):
        from core.permissions import IsTeacherOrAdmin

        if not IsTeacherOrAdmin().has_permission(request, self):
            return None, Response(status=status.HTTP_403_FORBIDDEN)
        tt = (
            TeacherTest.objects.select_related("created_by", "subject")
            .prefetch_related("lesson_links__lesson", "items", "groups")
            .filter(id=pk)
            .first()
        )
        if not tt:
            return None, Response(status=status.HTTP_404_NOT_FOUND)
        user = request.user
        if not user.is_admin_role and tt.created_by_id != user.id:
            return None, Response(status=status.HTTP_403_FORBIDDEN)
        return tt, None

    def retrieve(self, request, pk=None):
        tt, err = self._get_owned_test(request, pk)
        if err is not None:
            return err
        return Response(TeacherTestSerializer(tt).data)

    def _persist_teacher_test(self, request, *, tt=None):
        """Create or update a teacher test from the same write payload."""
        ser = TeacherTestWriteSerializer(data=request.data, instance=tt)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        user = request.user
        subject_id = data["subject"]
        assert_teacher_can_teach_subject(user, subject_id)
        if tt is not None and tt.subject_id != subject_id and not user.is_admin_role:
            return Response(
                {"subject": ["لا يمكن تغيير مادة اختبار موجود"]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        lesson_ids = list(dict.fromkeys(data["lesson_ids"]))
        question_ids = list(dict.fromkeys(data["question_ids"]))

        lessons_ok = set(
            Lesson.objects.filter(subject_id=subject_id, id__in=lesson_ids).values_list(
                "id", flat=True
            )
        )
        if set(lesson_ids) - lessons_ok:
            return Response(
                {"detail": "بعض الدروس لا تنتمي لهذه المادة"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        questions = list(
            CollectionQuestion.objects.filter(
                subject_id=subject_id, id__in=question_ids, needs_review=False
            )
        )
        by_id = {q.id: q for q in questions}
        if len(by_id) != len(question_ids):
            return Response(
                {"detail": "بعض الأسئلة غير موجودة في بنك التجميعات لهذه المادة"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        for qid in question_ids:
            q = by_id[qid]
            if q.lesson_id not in lessons_ok:
                return Response(
                    {"detail": f"السؤال {qid} لا ينتمي للدروس المحددة"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        group_ids = list(dict.fromkeys(data.get("group_ids") or []))
        allowed_g, _ = _teacher_scope(user)
        ok_groups = [g for g in group_ids if g in allowed_g or user.is_admin_role]
        if data.get("is_published", True) and not ok_groups:
            return Response(
                {"group_ids": ["اختر مجموعة واحدة على الأقل قبل النشر"]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if group_ids and not ok_groups:
            return Response(
                {"group_ids": ["المجموعات المحددة غير مسموحة لحسابك"]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        fields = {
            "name": data["name"].strip(),
            "review_mode": data.get("review_mode") or Exam.ReviewMode.FINAL,
            "is_published": data.get("is_published", True),
            "opens_at": data.get("opens_at"),
            "closes_at": data.get("closes_at"),
            "duration_mode": data.get("duration_mode")
            or TeacherTest.DurationMode.WHOLE,
            "duration_value": data.get("duration_value") or 60,
        }
        if tt is None:
            tt = TeacherTest.objects.create(
                subject_id=subject_id,
                created_by=user,
                **fields,
            )
            created = True
        else:
            for key, value in fields.items():
                setattr(tt, key, value)
            tt.save(update_fields=list(fields.keys()))
            created = False

        tt.groups.set(ok_groups)
        tt.lesson_links.all().delete()
        for lid in lesson_ids:
            TeacherTestLesson.objects.create(teacher_test=tt, lesson_id=lid)
        tt.items.all().delete()
        for i, qid in enumerate(question_ids):
            TeacherTestQuestion.objects.create(
                teacher_test=tt, question_id=qid, order=i
            )

        tt = TeacherTest.objects.prefetch_related(
            "lesson_links__lesson", "items", "groups", "created_by"
        ).get(id=tt.id)
        return Response(
            TeacherTestSerializer(tt).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def create(self, request):
        from core.permissions import IsTeacherOrAdmin

        if not IsTeacherOrAdmin().has_permission(request, self):
            return Response(status=status.HTTP_403_FORBIDDEN)
        return self._persist_teacher_test(request, tt=None)

    def update(self, request, pk=None):
        """Medium #22: allow editing published (and draft) teacher tests."""
        tt, err = self._get_owned_test(request, pk)
        if err is not None:
            return err
        return self._persist_teacher_test(request, tt=tt)

    def destroy(self, request, pk=None):
        tt, err = self._get_owned_test(request, pk)
        if err is not None:
            return err
        tt.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def question_bank(self, request):
        """All collection questions for selected lessons (any teacher) — for building a test."""
        from core.permissions import IsTeacherOrAdmin

        if not IsTeacherOrAdmin().has_permission(request, self):
            return Response(status=status.HTTP_403_FORBIDDEN)

        subject_id = request.query_params.get("subject")
        if not subject_id:
            return Response(
                {"detail": "subject مطلوب"}, status=status.HTTP_400_BAD_REQUEST
            )
        assert_teacher_can_teach_subject(request.user, subject_id)

        raw = request.query_params.get("lessons") or ""
        lesson_ids = [int(x) for x in raw.split(",") if x.strip().isdigit()]
        qs = CollectionQuestion.objects.filter(
            subject_id=subject_id, needs_review=False
        ).select_related("lesson")
        if lesson_ids:
            qs = qs.filter(lesson_id__in=lesson_ids)
        qs = qs.order_by("lesson__order_number", "difficulty", "id")

        rows = []
        for q in qs:
            rows.append(
                {
                    "id": q.id,
                    "lesson": q.lesson_id,
                    "lesson_title": q.lesson.title if q.lesson_id else "",
                    "difficulty": q.difficulty,
                    "text": q.text,
                    "text_image": q.text_image,
                    "options": q.options,
                    "correct_answer": q.correct_answer,
                    "video_bunny_id": q.video_bunny_id,
                }
            )
        return Response(rows)


def _exam_payload(exam):
    from django.db.models import Count, Q

    if not hasattr(exam, "_ann_correct"):
        stats = exam.answers.aggregate(
            _ann_correct=Count("id", filter=Q(is_correct=True)),
            _ann_wrong=Count("id", filter=Q(is_correct=False, skipped=False)),
        )
        exam._ann_correct = stats["_ann_correct"]
        exam._ann_wrong = stats["_ann_wrong"]

    answers = exam.answers.select_related(
        "question", "question__subject", "question__lesson"
    ).order_by("order")
    questions = [
        {
            "answer_id": a.id,
            "order": a.order,
            "selected_answer": a.selected_answer,
            "skipped": a.skipped,
            **QuestionPublicSerializer(a.question).data,
        }
        for a in answers
    ]
    return {
        "exam": ExamSerializer(exam).data,
        "questions": questions,
    }


class ExamDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, exam_id):
        from django.db.models import Count, Q

        exam = (
            Exam.objects.filter(id=exam_id, student=request.user)
            .select_related("subject", "teacher_test")
            .annotate(
                _ann_correct=Count("answers", filter=Q(answers__is_correct=True)),
                _ann_wrong=Count(
                    "answers",
                    filter=Q(answers__is_correct=False, answers__skipped=False),
                ),
            )
            .first()
        )
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if expire_exam_if_needed(exam):
            return Response(_exam_payload(exam))
        # Left during break → skip wait, open next section (brief 6.5).
        exam.resolve_break_on_load()
        return Response(_exam_payload(exam))

    def patch(self, request, exam_id):
        """Resume cursor + simulator section break / continue (Tasks 21–22)."""
        exam = Exam.objects.filter(
            id=exam_id, student=request.user, status=Exam.Status.IN_PROGRESS
        ).first()
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)

        action = (request.data.get("action") or "").strip()
        if action == "start_break":
            if not exam.start_section_break():
                return Response(
                    {"detail": "لا يمكن بدء استراحة لهذا القسم"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(_exam_payload(exam))
        if action == "continue_section":
            if not exam.break_pending and not exam.sections_locked:
                return Response(
                    {"detail": "لا توجد استراحة جارية"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if exam.break_pending:
                exam.advance_from_break()
            return Response(_exam_payload(exam))

        if "last_question_index" in request.data:
            try:
                idx = int(request.data.get("last_question_index"))
            except (TypeError, ValueError):
                return Response(
                    {"detail": "last_question_index غير صالح"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            idx = max(0, min(idx, max(0, exam.question_count - 1)))
            # Simulator: cursor must stay inside the unlocked section.
            if exam.sections_locked and not exam.break_pending:
                rng = exam.section_range(exam.current_section)
                if rng:
                    idx = max(rng[0], min(idx, rng[1]))
            exam.last_question_index = idx
            exam.save(update_fields=["last_question_index"])
        return Response(
            {
                "last_question_index": exam.last_question_index,
                "section_size": exam.section_size,
                "current_section": exam.current_section,
                "break_pending": exam.break_pending,
            }
        )

    def delete(self, request, exam_id):
        """Drop an unfinished attempt and its answer rows. Finished results stay."""
        exam = Exam.objects.filter(id=exam_id, student=request.user).first()
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if exam.status != Exam.Status.IN_PROGRESS:
            return Response(
                {"detail": "الاختبار المنتهي لا يُحذف"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        exam.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AnswerView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, exam_id):
        exam = Exam.objects.filter(id=exam_id, student=request.user).first()
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        if exam.status != Exam.Status.IN_PROGRESS:
            return Response(
                {"detail": "الاختبار منتهٍ"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        answer_id = request.data.get("answer_id")
        selected = request.data.get("selected", "")
        skipped = bool(request.data.get("skipped", False))
        ans = exam.answers.filter(id=answer_id).select_related("question").first()
        if not ans:
            return Response(status=status.HTTP_404_NOT_FOUND)
        # Task 22: finished sections locked on the API (simulators only).
        if not exam.order_is_answerable(ans.order):
            return Response(
                {
                    "detail": "هذا القسم مغلق — لن تتمكن من الرجوع إلى الأسئلة التي انتهت أو الإجابة أثناء الاستراحة"
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        ans.selected_answer = selected
        ans.skipped = skipped
        ans.is_correct = (not skipped) and selected == ans.question.correct_answer
        ans.answered_at = timezone.now()
        ans.save(
            update_fields=["selected_answer", "skipped", "is_correct", "answered_at"]
        )
        if ans.selected_answer:
            StudentPracticeAnswer.objects.update_or_create(
                student=request.user,
                kind=StudentPracticeAnswer.Kind.COLLECTION,
                question_id=ans.question_id,
                defaults={
                    "selected_answer": ans.selected_answer,
                    "is_correct": ans.is_correct,
                },
            )

        q = ans.question
        video_after = (
            q.video_bunny_id
            if q.video_timing == q.VideoTiming.AFTER and q.video_bunny_id
            else ""
        )
        return Response(
            {
                "saved": True,
                "is_correct": ans.is_correct,
                "correct_answer": q.correct_answer,
                "written_correction": getattr(q, "written_correction", None)
                or getattr(q, "explanation", "")
                or "",
                "explanation_image": getattr(q, "explanation_image", "") or "",
                "video_bunny_id": video_after,
            }
        )


def _sync_collection_practice(exam):
    """Any answered bank question counts toward the easy-gold daily task."""
    rows = exam.answers.exclude(selected_answer="").exclude(selected_answer__isnull=True)
    for ans in rows.only("question_id", "selected_answer", "is_correct"):
        StudentPracticeAnswer.objects.update_or_create(
            student_id=exam.student_id,
            kind=StudentPracticeAnswer.Kind.COLLECTION,
            question_id=ans.question_id,
            defaults={
                "selected_answer": ans.selected_answer,
                "is_correct": ans.is_correct,
            },
        )


def finalize_exam(exam, auto=False):
    """Score an attempt. Unanswered rows are skipped, not wrong."""
    if exam.status in (Exam.Status.FINISHED, Exam.Status.AUTO_SUBMITTED):
        return exam
    exam.answers.filter(Q(selected_answer="") | Q(selected_answer__isnull=True)).update(
        skipped=True,
        is_correct=False,
    )
    total = exam.answers.count()
    correct = exam.answers.filter(is_correct=True).count()
    exam.score_percent = round((correct / total) * 100, 1) if total else 0
    exam.status = Exam.Status.AUTO_SUBMITTED if auto else Exam.Status.FINISHED
    exam.finished_at = timezone.now()
    exam.break_pending = False
    exam.save()
    _sync_collection_practice(exam)
    return exam


def expire_exam_if_needed(exam):
    """A timed attempt left open past ends_at is submitted so the score counts."""
    ends = exam.ends_at
    if exam.status != Exam.Status.IN_PROGRESS or not ends or ends > timezone.now():
        return False
    finalize_exam(exam, auto=True)
    return True


def matching_open_exam(user, exam_type, lesson_ids):
    """In-progress attempt for the same lesson set, so leaving can be resumed."""
    wanted = {int(x) for x in lesson_ids}
    qs = (
        Exam.objects.filter(
            student=user,
            status=Exam.Status.IN_PROGRESS,
            exam_type=exam_type,
        )
        .prefetch_related("lessons")
        .order_by("-started_at")[:30]
    )
    for exam in qs:
        if expire_exam_if_needed(exam):
            continue
        have = {row.lesson_id for row in exam.lessons.all()}
        if have == wanted:
            return exam
    return None


class FinishView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, exam_id):
        exam = Exam.objects.filter(id=exam_id, student=request.user).first()
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        auto = bool(request.data.get("auto") or request.data.get("timed_out"))
        finalize_exam(exam, auto=auto)
        return Response(ExamSerializer(exam).data)


class OpenExamsView(APIView):
    """Attempts the student left before finishing."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        exams = list(
            Exam.objects.filter(
                student=request.user, status=Exam.Status.IN_PROGRESS
            )
            .select_related("subject", "teacher_test")
            .order_by("-started_at")
        )
        still_open = [exam for exam in exams if not expire_exam_if_needed(exam)]
        return Response(ExamSerializer(still_open, many=True).data)


class MyResultsView(APIView):
    """
    GET /api/results/?period=all|today|7d|30d|90d
    Dashboard payload for Page 7 (Task 25). Legacy flat list: ?format=list
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Count, Q

        from assessments.results_analytics import build_results_dashboard

        if request.query_params.get("format") == "list":
            exams = (
                Exam.objects.filter(
                    student=request.user, status__in=["finished", "auto_submitted"]
                )
                .select_related("subject")
                .annotate(
                    _ann_correct=Count("answers", filter=Q(answers__is_correct=True)),
                    _ann_wrong=Count(
                        "answers",
                        filter=Q(answers__is_correct=False, answers__skipped=False),
                    ),
                )
                .order_by("-finished_at", "-id")
            )
            return Response(ExamSerializer(exams, many=True).data)

        period = request.query_params.get("period")
        return Response(build_results_dashboard(request.user, period))


class ExamReviewView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, exam_id):
        exam = Exam.objects.filter(id=exam_id, student=request.user).first()
        if not exam:
            return Response(status=status.HTTP_404_NOT_FOUND)
        answers = exam.answers.select_related(
            "question", "question__subject", "question__lesson"
        ).order_by("order")
        if request.query_params.get("filter") == "wrong":
            answers = answers.filter(is_correct=False, skipped=False).exclude(
                selected_answer=""
            )
        return Response(
            {
                "exam": ExamSerializer(exam).data,
                "answers": ExamAnswerReviewSerializer(answers, many=True).data,
            }
        )
