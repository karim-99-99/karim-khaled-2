from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.models import User
from core.permissions import IsAdmin, IsTeacherOrAdmin
from .models import GroupStudent, GroupTeacher, StudyGroup
from .prefetch import group_student_links_queryset, study_group_queryset
from .serializers import (
    GroupStudentSerializer,
    GroupTeacherSerializer,
    StudyGroupSerializer,
)


class AdminGroupViewSet(viewsets.ModelViewSet):
    """Admin-only group management."""

    serializer_class = StudyGroupSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        return study_group_queryset()

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    @action(detail=True, methods=["get", "post"])
    def students(self, request, pk=None):
        group = self.get_object()
        if request.method == "POST":
            student_id = request.data.get("student_id")
            student = get_object_or_404(User, id=student_id, role=User.Role.STUDENT)
            link, created = GroupStudent.objects.get_or_create(
                group=group, student=student
            )
            if not created:
                return Response(
                    {"detail": "الطالب موجود بالفعل في هذه المجموعة"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(GroupStudentSerializer(link).data, status=201)
        links = group_student_links_queryset(group)
        return Response(GroupStudentSerializer(links, many=True).data)

    @action(detail=True, methods=["delete"], url_path="students/(?P<student_id>[^/.]+)")
    def remove_student(self, request, pk=None, student_id=None):
        group = self.get_object()
        deleted, _ = GroupStudent.objects.filter(
            group=group, student_id=student_id
        ).delete()
        if not deleted:
            return Response(
                {"detail": "الطالب غير موجود في هذه المجموعة"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(
        detail=True,
        methods=["post"],
        url_path="students/(?P<student_id>[^/.]+)/move",
    )
    def move_student(self, request, pk=None, student_id=None):
        """Move a student from this group to another (one group per student)."""
        group = self.get_object()
        target_id = request.data.get("target_group_id") or request.data.get("group_id")
        if not target_id:
            return Response(
                {"detail": "اختر المجموعة الهدف"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target = get_object_or_404(StudyGroup, id=target_id)
        if int(target.id) == int(group.id):
            return Response(
                {"detail": "الطالب موجود بالفعل في هذه المجموعة"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        link = GroupStudent.objects.filter(group=group, student_id=student_id).first()
        if not link:
            return Response(
                {"detail": "الطالب غير موجود في هذه المجموعة"},
                status=status.HTTP_404_NOT_FOUND,
            )
        # Enforce single-group membership: drop any other links then attach to target.
        GroupStudent.objects.filter(student_id=student_id).exclude(id=link.id).delete()
        link.group = target
        link.save(update_fields=["group"])
        return Response(GroupStudentSerializer(link).data)

    @action(detail=True, methods=["get", "post"])
    def teachers(self, request, pk=None):
        group = self.get_object()
        if request.method == "POST":
            from core.access import teacher_account_subject_ids

            teacher_id = request.data.get("teacher_id")
            subject_id = request.data.get("subject")
            teacher = get_object_or_404(User, id=teacher_id, role=User.Role.TEACHER)
            account_subjects = teacher_account_subject_ids(teacher)
            if subject_id in (None, "", "null"):
                subject_id = teacher.taught_subject_id
            try:
                subject_id = int(subject_id) if subject_id is not None else None
            except (TypeError, ValueError):
                subject_id = None
            if not subject_id:
                return Response(
                    {
                        "detail": (
                            "حدد مادة المدرس في حسابه أولاً، أو اختر مادة من مواده فقط."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if subject_id not in account_subjects:
                subject_label = (
                    teacher.taught_subject.name
                    if teacher.taught_subject_id
                    else "غير محددة"
                )
                return Response(
                    {
                        "detail": (
                            "لا يمكن إضافة المدرس لمادة غير مادته. "
                            f"مادة المدرس: {subject_label}."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            existing = (
                GroupTeacher.objects.filter(group=group, subject_id=subject_id)
                .select_related("teacher", "subject")
                .first()
            )
            if existing and existing.teacher_id == teacher.id:
                return Response(
                    {"detail": "المدرس مضاف بالفعل لهذه المادة في المجموعة"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if existing and existing.teacher_id != teacher.id:
                replace = request.data.get("replace_existing") in (
                    True,
                    "true",
                    "1",
                    1,
                )
                if not replace:
                    name = existing.teacher.full_name or f"#{existing.teacher_id}"
                    subj = existing.subject.name if existing.subject_id else "المادة"
                    return Response(
                        {
                            "detail": (
                                f"المادة «{subj}» لديها مدرس بالفعل في هذه المجموعة: {name}. "
                                "أكّد الاستبدال إن أردت تعيين المدرس الجديد بدلًا منه."
                            ),
                            "code": "subject_teacher_exists",
                            "existing_teacher_id": existing.teacher_id,
                            "existing_teacher_name": name,
                            "existing_link_id": existing.id,
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                from django.utils import timezone
                from scheduling.models import Session

                future = Session.objects.filter(
                    group=group,
                    subject_id=subject_id,
                    start_time__gt=timezone.now(),
                )
                move = request.data.get("move_future")
                if future.exists() and move in (None, ""):
                    return Response(
                        {
                            "detail": (
                                f"فيه {future.count()} حصص جاية على المدرس الحالي. "
                                "انقلها للمدرس الجديد لو فاضي، أو سيبها زي ما هي."
                            ),
                            "code": "future_sessions",
                            "future_count": future.count(),
                        },
                        status=status.HTTP_409_CONFLICT,
                    )
                existing.teacher = teacher
                existing.save(update_fields=["teacher"])
                if str(move) in ("1", "true", "True"):
                    for session in future:
                        clash = Session.objects.filter(
                            teacher=teacher,
                            start_time__lt=session.end_time,
                        ).exclude(pk=session.pk)
                        busy = any(
                            row.start_time < session.end_time and row.end_time > session.start_time
                            for row in clash
                        )
                        if not busy:
                            session.teacher = teacher
                            session.teacher_name = teacher.full_name or ""
                            session.save(update_fields=["teacher", "teacher_name"])
                return Response(GroupTeacherSerializer(existing).data, status=200)

            link = GroupTeacher.objects.create(
                group=group, teacher=teacher, subject_id=subject_id
            )
            # Do not invent new TeacherSubjectRole subjects here — account subjects only.
            return Response(GroupTeacherSerializer(link).data, status=201)
        links = group.teacher_links.select_related("teacher", "subject")
        return Response(GroupTeacherSerializer(links, many=True).data)

    @action(detail=True, methods=["delete"], url_path="teachers/(?P<link_id>[^/.]+)")
    def remove_teacher(self, request, pk=None, link_id=None):
        deleted, _ = GroupTeacher.objects.filter(group_id=pk, id=link_id).delete()
        if not deleted:
            return Response(
                {"detail": "المدرس غير موجود في هذه المجموعة"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class TeacherGroupViewSet(viewsets.ReadOnlyModelViewSet):
    """Teacher sees ONLY groups they are assigned to (scoped server-side)."""

    serializer_class = StudyGroupSerializer
    permission_classes = [IsTeacherOrAdmin]

    def get_queryset(self):
        user = self.request.user
        if user.is_admin_role:
            return study_group_queryset()
        group_ids = GroupTeacher.objects.filter(teacher=user).values_list(
            "group_id", flat=True
        )
        return study_group_queryset(StudyGroup.objects.filter(id__in=group_ids))

    @action(detail=True, methods=["get"])
    def students(self, request, pk=None):
        group = self.get_object()
        links = group_student_links_queryset(group)
        status_filter = request.query_params.get("status")
        data = GroupStudentSerializer(links, many=True).data
        if status_filter in ("active", "expired", "none"):
            data = [d for d in data if d["subscription_status"] == status_filter]
        return Response(data)
