from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from accounts.parent_views import (
    admin_parent_link,
    my_parent_link,
    student_parent_reports,
    telegram_bot_webhook,
)
from accounts.telegram_views import (
    telegram_begin,
    telegram_complete,
    telegram_start,
    telegram_status,
)
from accounts.complete_profile import complete_profile
from accounts.impersonation import admin_enter_user, admin_trial_student, admin_trial_student_clear
from accounts.accounting_key import (
    accounting_groups,
    accounting_payments,
    accounting_students,
    accounting_subscriptions,
    admin_accounting_key,
    admin_accounting_key_revoke,
)
from accounts.password_reset import confirm_password_reset, request_password_reset
from accounts.views import (
    LoginView,
    MeView,
    RefreshView,
    RegisterView,
    admin_accounts,
    available_students,
    change_password,
    delete_user,
    set_teacher_subject,
    set_user_active,
    set_user_password,
    set_user_role,
    teacher_list,
)
from accounts.admin_students import (
    admin_student_assign,
    admin_student_detail,
    admin_student_list,
)
from assessments.practice_views import (
    CollectionCompletionView,
    DailyTasksPageView,
    PracticeAnswerView,
)
from core.landing_public import landing_stats
from assessments.task_links import (
    TeacherTasksBoardView,
    TeacherTasksCollectionTreeView,
    TeacherTasksLinksView,
)
from assessments.views import (
    AnswerView,
    CollectionQuestionViewSet,
    CollectionSubLessonViewSet,
    HomeworkSubLessonViewSet,
    ImportCollectionQuestionsView,
    ImportHomeworkQuestionsView,
    ExamDetailView,
    ExamReviewView,
    FinishView,
    OpenExamsView,
    HomeworkQuestionViewSet,
    MyResultsView,
    StartSimulatorView,
    StartTeacherTestView,
    StudentHomeworkView,
    TeacherTestViewSet,
    simulator_options,
)
from billing.views import (
    AdminPaymentViewSet,
    AdminSubscriptionViewSet,
    admin_activate_trial,
    admin_cancel_trial,
    admin_create_billing_offer,
    admin_grant_subscription,
    admin_issue_due_installments,
    admin_mark_offer_paid,
    admin_set_custom_installments,
    checkout,
    my_subscription,
    open_my_installment,
    open_my_offer,
    request_my_free_trial,
    stripe_webhook,
    subscription_plans,
    payment_status,
)
from billing.admin_billing import (
    admin_billing_students,
    admin_cancel_diamond,
    admin_payment_plan,
    admin_postpone,
    admin_record_payment,
    admin_send_diamond,
    admin_undo_payment,
    cancel_my_diamond,
)
from catalog.views import (
    LessonSectionViewSet,
    LessonViewSet,
    SubjectViewSet,
    admin_lesson_board,
    admin_lesson_unlocks,
)
from core.views import (
    health,
    home_free_content,
    marketing_seats,
    next_session,
    public_site_tracking,
    teacher_assignments,
    teacher_student_analytics,
    time_rules_snapshot,
    video_token,
)
from groups.views import AdminGroupViewSet, TeacherGroupViewSet
from scheduling.lock_views import admin_schedule_locks
from scheduling.follow import (
    admin_follow_detail,
    admin_follow_list,
    admin_follow_remind,
    admin_follow_student,
)
from scheduling.views import (
    SessionViewSet,
    admin_closed_windows,
    session_rate,
    teacher_availability,
    teacher_classes,
    teacher_home,
    teacher_remind_student,
)

router = DefaultRouter()
router.register("subjects", SubjectViewSet, basename="subject")
router.register("lessons", LessonViewSet, basename="lesson")
router.register("lesson-sections", LessonSectionViewSet, basename="lesson-section")
router.register("sessions", SessionViewSet, basename="session")
router.register("homework-questions", HomeworkQuestionViewSet, basename="homework")
router.register("collection-questions", CollectionQuestionViewSet, basename="collection")
router.register(
    "collection-sub-lessons", CollectionSubLessonViewSet, basename="collection-sub-lesson"
)
router.register(
    "homework-sub-lessons", HomeworkSubLessonViewSet, basename="homework-sub-lesson"
)
router.register("admin/groups", AdminGroupViewSet, basename="admin-group")
router.register("teacher/groups", TeacherGroupViewSet, basename="teacher-group")
router.register("admin/subscriptions", AdminSubscriptionViewSet, basename="admin-sub")
router.register("admin/payments", AdminPaymentViewSet, basename="admin-payment")

api_patterns = [
    # Auth
    path("auth/register/", RegisterView.as_view()),
    path("auth/login/", LoginView.as_view()),
    path("auth/refresh/", RefreshView.as_view()),
    path("auth/me/", MeView.as_view()),
    path("auth/change-password/", change_password),
    path("auth/complete-profile/", complete_profile),
    path("auth/password-reset/", request_password_reset),
    path("auth/password-reset/confirm/", confirm_password_reset),
    path("auth/telegram/status/", telegram_status),
    path("auth/telegram/start/", telegram_start),
    path("auth/telegram/begin/", telegram_begin),
    path("auth/telegram/callback/", telegram_complete),
    path("auth/telegram/complete/", telegram_complete),
    path("auth/parent-link/", my_parent_link),
    path("telegram/bot/webhook/", telegram_bot_webhook),
    path(
        "teacher/students/<int:student_id>/reports/",
        student_parent_reports,
    ),
    path(
        "admin/students/<int:student_id>/parent-link/",
        admin_parent_link,
    ),
    # Public / video
    path("health/", health),
    path("public/landing-stats/", landing_stats),
    path("public/site-tracking/", public_site_tracking),
    path("admin/marketing-seats/", marketing_seats),
    path("home/free-content/", home_free_content),
    path("home/next-session/", next_session),
    path("home/time-rules/", time_rules_snapshot),
    path("videos/<str:bunny_id>/token/", video_token),
    # Admin user management
    path("admin/accounts/", admin_accounts),
    path("admin/students/", admin_student_list),
    path("admin/students/assign/", admin_student_assign),
    path("admin/students/<int:user_id>/", admin_student_detail),
    path("admin/available-students/", available_students),
    path("admin/teachers/", teacher_list),
    path("admin/users/<int:user_id>/set-active/", set_user_active),
    path("admin/users/<int:user_id>/set-role/", set_user_role),
    path("admin/users/<int:user_id>/set-subject/", set_teacher_subject),
    path("admin/users/<int:user_id>/set-password/", set_user_password),
    path("admin/users/<int:user_id>/enter/", admin_enter_user),
    path("admin/trial-student/", admin_trial_student),
    path("admin/trial-student/clear/", admin_trial_student_clear),
    path("admin/accounting-key/", admin_accounting_key),
    path("admin/accounting-key/revoke/", admin_accounting_key_revoke),
    path("accounting/students/", accounting_students),
    path("accounting/subscriptions/", accounting_subscriptions),
    path("accounting/payments/", accounting_payments),
    path("accounting/groups/", accounting_groups),
    path("admin/users/<int:user_id>/delete/", delete_user),
    path("admin/lesson-unlocks/", admin_lesson_unlocks),
    path("admin/lesson-board/", admin_lesson_board),
    path("admin/follow/", admin_follow_list),
    path("admin/follow/<int:session_id>/", admin_follow_detail),
    path("admin/follow/<int:session_id>/remind/", admin_follow_remind),
    path("admin/follow/students/<int:student_id>/", admin_follow_student),
    path("admin/users/<int:user_id>/grant-subscription/", admin_grant_subscription),
    path("admin/users/<int:user_id>/activate-trial/", admin_activate_trial),
    path("admin/users/<int:user_id>/cancel-trial/", admin_cancel_trial),
    path(
        "admin/users/<int:user_id>/billing/custom-installments/",
        admin_set_custom_installments,
    ),
    path(
        "admin/users/<int:user_id>/billing/offers/",
        admin_create_billing_offer,
    ),
    path(
        "admin/users/<int:user_id>/billing/offers/<int:offer_id>/mark-paid/",
        admin_mark_offer_paid,
    ),
    path("admin/billing/issue-due-installments/", admin_issue_due_installments),
    path("stripe/webhook/", stripe_webhook),
    # Bulk question import (must precede the router's collection-questions/<pk>/)
    path("collection-questions/import/", ImportCollectionQuestionsView.as_view()),
    path("homework-questions/import/", ImportHomeworkQuestionsView.as_view()),
    # Exams
    path("exams/open/", OpenExamsView.as_view()),
    path("exams/simulator/", StartSimulatorView.as_view()),
    path("exams/simulator/options/", simulator_options),
    path("exams/teacher/", StartTeacherTestView.as_view()),
    path(
        "teacher-tests/question-bank/",
        TeacherTestViewSet.as_view({"get": "question_bank"}),
    ),
    path("teacher-tests/", TeacherTestViewSet.as_view({"get": "list", "post": "create"})),
    path(
        "teacher-tests/<int:pk>/",
        TeacherTestViewSet.as_view(
            {"get": "retrieve", "put": "update", "patch": "update", "delete": "destroy"}
        ),
    ),
    path("exams/<int:exam_id>/", ExamDetailView.as_view()),
    path("exams/<int:exam_id>/answer/", AnswerView.as_view()),
    path("exams/<int:exam_id>/finish/", FinishView.as_view()),
    path("exams/<int:exam_id>/review/", ExamReviewView.as_view()),
    path("results/", MyResultsView.as_view()),
    path("my-homework/", StudentHomeworkView.as_view()),
    path("daily-tasks/", DailyTasksPageView.as_view()),
    path("practice-answers/", PracticeAnswerView.as_view()),
    path("collection-completion/", CollectionCompletionView.as_view()),
    # Billing
    path("subscription/", my_subscription),
    path("subscription/plans/", subscription_plans),
    path("subscription/checkout/", checkout),
    path("subscription/trial/request/", request_my_free_trial),
    path("subscription/installments/open/", open_my_installment),
    path("subscription/offers/open/", open_my_offer),
    path("subscription/payment-status/", payment_status),
    path("subscription/diamond/cancel/", cancel_my_diamond),
    path("admin/payment-plan/", admin_payment_plan),
    path("admin/billing/students/", admin_billing_students),
    path("admin/payments/<int:payment_id>/undo/", admin_undo_payment),
    path("admin/users/<int:user_id>/billing/diamond/", admin_send_diamond),
    path("admin/users/<int:user_id>/billing/diamond/cancel/", admin_cancel_diamond),
    path("admin/users/<int:user_id>/billing/record-payment/", admin_record_payment),
    path("admin/users/<int:user_id>/billing/postpone/", admin_postpone),
    # Teacher scheduling helpers
    path("teacher/assignments/", teacher_assignments),
    path("teacher/availability/", teacher_availability),
    path("admin/closed-windows/", admin_closed_windows),
    path("admin/schedule-locks/", admin_schedule_locks),
    path("teacher/home/", teacher_home),
    path("teacher/classes/", teacher_classes),
    path(
        "teacher/students/<int:student_id>/remind/",
        teacher_remind_student,
    ),
    path("sessions/<int:pk>/rate/", session_rate),
    # Teacher tasks board (Task 17)
    path("teacher/tasks-board/", TeacherTasksBoardView.as_view()),
    path("teacher/tasks-board/tree/", TeacherTasksCollectionTreeView.as_view()),
    path("teacher/tasks-board/links/", TeacherTasksLinksView.as_view()),
    # Analytics
    path("teacher/students/<int:student_id>/analytics/", teacher_student_analytics),
    # Routers
    path("", include(router.urls)),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include(api_patterns)),
]
