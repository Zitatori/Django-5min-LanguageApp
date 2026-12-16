from core.views.learning_retention import learning_retention
from core.views.note_translation import note_translation
from core.views.learner_brief import learner_brief
from core.views.currency import set_display_currency
from core.views.learner_levels import learner_levels
from core.views.admin import admin_lesson_records
from django.urls import path
from core.views.study_notes import study_notes, study_note_detail
from core.views.cheatsheets import cheatsheets, cheatsheet_detail
from core.views.admin_study_notes import admin_study_notes, admin_study_note_detail
from . import views
from .views import VideoRoomView
from core.views.admin import admin_dashboard, update_tutor_languages, update_user_languages, delete_user, update_user_points, grant_initial_points_all, process_withdrawal, grant_gold, revoke_gold, session_create, session_edit, session_delete, toggle_user_star
from core.views.profile import profile, purchase_points, request_withdrawal, transfer_points, request_gold, update_display_name




from core.views.home import session_attendance

urlpatterns = [
    path("dashboard/learning-retention/", learning_retention, name="learning_retention"),
    path('sessions/<int:session_id>/attendance/', session_attendance, name='session_attendance'),
    path('lesson-notes/<int:note_id>/translation/', note_translation, name='note_translation'),
    path('lesson/<int:match_id>/learner-brief/', learner_brief, name='learner_brief'),
    path("display-currency/", set_display_currency, name="set_display_currency"),
    path('admin-dashboard/user/<int:user_id>/lesson-records/', admin_lesson_records, name='admin_user_lesson_records'),
    path('admin-dashboard/match/<int:match_id>/lesson-records/', admin_lesson_records, name='admin_match_lesson_records'),
    path('admin-dashboard/user/<int:user_id>/study-notes/', admin_study_notes, name='admin_study_notes'),
    path('admin-dashboard/user/<int:user_id>/study-notes/<uuid:pk>/', admin_study_note_detail, name='admin_study_note_detail'),
    path("study-cheatsheets/", cheatsheets, name="cheatsheets"),
    path("study-cheatsheets/<uuid:pk>/", cheatsheet_detail, name="cheatsheet_detail"),
    path("study-notes/", study_notes, name="study_notes"),
    path("study-notes/<uuid:pk>/", study_note_detail, name="study_note_detail"),
    path("", views.home, name="home"),
    path("privacy/", views.privacy, name="privacy"),
    path("request/", views.create_request, name="create_request"),
    path("request/online-counts/", views.student_online_counts, name="student_online_counts"),
    path("request/admin-chat/", views.request_admin_chat, name="request_admin_chat"),
    path("match/<int:request_id>/", views.request_detail, name="request_detail"),
    path("tutor/dashboard/", views.tutor_dashboard, name="tutor_dashboard"),
    path("interview/request/", views.create_interview_request, name="create_interview_request"),
    path("video-room/", VideoRoomView.as_view(), name="video_room"),
    path("signup/", views.signup, name="signup"),
    path("history/", views.student_history, name="student_history"),
    path("tutor/match-status/", views.tutor_match_status, name="tutor_match_status"),
    path("tutor/set-offline/", views.tutor_set_offline, name="tutor_set_offline"),

    # レッスンルーム
    path("lesson/room/<int:match_id>/", views.lesson_room, name="lesson_room"),
    path("lesson/room/<int:match_id>/end/", views.lesson_end, name="lesson_end"),
    path("lesson/room/<int:match_id>/diag/", views.lesson_call_diag, name="lesson_call_diag"),
    path("lesson/room/<int:match_id>/continue-options/", views.lesson_continue_options, name="lesson_continue_options"),
    path("lesson/room/<int:match_id>/extend/", views.lesson_extend, name="lesson_extend"),
    path("lesson/room/<int:match_id>/next-tutor/", views.lesson_next_tutor, name="lesson_next_tutor"),
    path("lesson/room/<int:match_id>/rating/", views.lesson_rating, name="lesson_rating"),
    path("lesson/room/<int:match_id>/note/", views.lesson_note, name="lesson_note"),

    #アドミンページ
    path('admin-dashboard/', admin_dashboard, name='admin_dashboard'),
    path('admin-dashboard/tutor/<int:tutor_id>/languages/', update_tutor_languages, name='update_tutor_languages'),
    path('admin-dashboard/user/<int:user_id>/languages/', update_user_languages, name='update_user_languages'),
    path('admin-dashboard/user/<int:user_id>/delete/', delete_user, name='delete_user'),
    path('admin-dashboard/user/<int:user_id>/points/', update_user_points, name='update_user_points'),
    path('admin-dashboard/grant-initial-points/', grant_initial_points_all, name='grant_initial_points_all'),

    # プロフィール・ポイント
    path('profile/', profile, name='profile'),
    path('profile/levels/', learner_levels, name='learner_levels'),
    path('points/purchase/', purchase_points, name='purchase_points'),
    path('points/withdraw/', request_withdrawal, name='request_withdrawal'),
    path('points/transfer/', transfer_points, name='transfer_points'),

    # 引き出し申請処理（admin用）
    path('admin-dashboard/withdrawal/<int:withdrawal_id>/', process_withdrawal, name='process_withdrawal'),

    # Gold メンバーシップ
    path('profile/display-name/', update_display_name, name='update_display_name'),
    path('gold/request/', request_gold, name='request_gold'),
    path('admin-dashboard/user/<int:user_id>/grant-gold/', grant_gold, name='grant_gold'),
    path('admin-dashboard/user/<int:user_id>/revoke-gold/', revoke_gold, name='revoke_gold'),

    path('admin-dashboard/user/<int:user_id>/star/', toggle_user_star, name='toggle_user_star'),

    # Upcoming Sessions CRUD
    path('admin-dashboard/sessions/create/', session_create, name='session_create'),
    path('admin-dashboard/sessions/<int:session_id>/edit/', session_edit, name='session_edit'),
    path('admin-dashboard/sessions/<int:session_id>/delete/', session_delete, name='session_delete'),
]
