from core.services.learning_progress import learning_progress
from core.services.phrases import conversation_phrases
from core.services.learner_levels import self_level
from core.services.lesson_lifecycle import active_calls, completed_lessons, settle_points
from django.http import HttpResponseForbidden
from django.contrib import messages
from django.db import transaction
from django.utils.translation import gettext as _
from core.services.learner_brief import brief_history
from core.services.topic_suggestions import fresh_topics
from core.forms import ConversationNoteForm
from core.services.turn import ice_servers
from core.services.call_diagnostics import log_call_diagnostics
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import TemplateView

from core.models import QuickLessonMatch, TutorProfile, PointBalance, GoldMembership, ConversationNote
from django.utils import timezone as tz


class VideoRoomView(TemplateView):
    template_name = "video_room.html"


def video_room(request):
    return render(request, "video_room.html")


@login_required
def lesson_room(request, match_id: int):
    match = get_object_or_404(QuickLessonMatch, id=match_id)

    if request.user.pk not in (match.request.student.user_id, match.tutor.user_id):
        return HttpResponseForbidden()
    if not QuickLessonMatch.objects.filter(pk=match.pk).filter(active_calls()).exists():
        return redirect('create_request' if request.user == match.request.student.user else 'tutor_dashboard')

    # 生徒は残高1pt以上ないと入室不可（Gold会員は免除）
    is_student = (request.user == match.request.student.user)
    if is_student:
        is_gold = False
        try:
            m = request.user.gold_membership
            is_gold = m.expires_at > tz.now()
        except Exception:
            pass

        if not is_gold and not match.started_at:
            balance = PointBalance.objects.filter(user=request.user).first()
            if not balance or balance.student_balance < 1:
                return redirect('purchase_points')

    now = timezone.now()

    # 各フィールドを個別にアトミック更新（同時入室による上書きを防ぐ）
    if request.user == match.request.student.user and not match.student_joined_at:
        QuickLessonMatch.objects.filter(pk=match.pk, student_joined_at__isnull=True).update(
            student_joined_at=now
        )
        match.refresh_from_db()

    if request.user == match.tutor.user and not match.tutor_joined_at:
        TutorProfile.objects.filter(pk=match.tutor.pk).update(is_online=False)
        QuickLessonMatch.objects.filter(pk=match.pk, tutor_joined_at__isnull=True).update(
            tutor_joined_at=now
        )
        match.refresh_from_db()
    elif request.user == match.tutor.user:
        TutorProfile.objects.filter(pk=match.tutor.pk).update(is_online=False)

    # started_at/end_at はWebSocketコンシューマーが設定する（WSで実際に両者が繋がった瞬間が基準）
    remaining_seconds = None

    if request.user == match.request.student.user:
        partner_user = match.tutor.user
    else:
        partner_user = match.request.student.user

    partner_name = partner_user.first_name or partner_user.username
    if partner_user.is_superuser:
        partner_badge = "dev"
    elif partner_user.is_staff:
        partner_badge = "admin"
    else:
        partner_badge = None
        try:
            gm = partner_user.gold_membership
            if gm.expires_at > tz.now():
                partner_badge = "gold"
        except Exception:
            pass

    if is_student:
        # Rating and notes are written later from the lesson history.
        after_lesson_url = reverse('create_request')
        previous_notes = []
        is_first_session = False
    else:
        after_lesson_url = reverse('lesson_note', args=[match.id])
        previous_notes = brief_history(match.request.student_id, match.request.language_id)
        is_first_session = len(previous_notes) == 0

    selected_level = self_level(match.request.student.user, match.request.language.code)
    context = {
        "ice_servers": ice_servers(label=f"match-{match.pk}"),
        "conversation_phrases": conversation_phrases(match.request.language.code, selected_level) if is_student and selected_level in ("A1", "A2") else [],
        "match": match,
        "self_selected_level": selected_level,
        "remaining_seconds": remaining_seconds,
        "timer_end_at": match.end_at,
        "after_lesson_url": after_lesson_url,
        "partner_name": partner_name,
        "partner_initial": partner_name[0].upper() if partner_name else "?",
        "partner_badge": partner_badge,
        "is_student": is_student,
        "previous_notes": previous_notes,
        "is_first_session": is_first_session,
        "question_note": previous_notes[0] if previous_notes else None,
        "fresh_topics": [] if is_student else fresh_topics(match.request.language.code, len(previous_notes)),
    }

    return render(request, "core/lesson_room.html", context)


@login_required
@require_POST
def lesson_call_diag(request, match_id: int):
    """Logs where a lesson call connected or failed, for the two people in it."""
    match = get_object_or_404(QuickLessonMatch.objects.select_related('request__student', 'tutor'), id=match_id)
    if request.user.pk not in (match.request.student.user_id, match.tutor.user_id):
        return HttpResponseForbidden()
    if len(request.body) > 4000:
        return JsonResponse({'ok': False}, status=413)
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'ok': False}, status=400)
    if not isinstance(data, dict):
        return JsonResponse({'ok': False}, status=400)
    log_call_diagnostics(match.pk, data)
    return JsonResponse({'ok': True})


@login_required
@require_POST
def lesson_end(request, match_id: int):
    """レッスン途中退出・タイムアップ時に end_at を今に縮める。
    チューターもオフライン化する（次のポーリングで自動復帰するが意図的退出扱い）。
    """
    with transaction.atomic():
        match = get_object_or_404(QuickLessonMatch.objects.select_for_update(), id=match_id)
        if request.user.pk not in (match.request.student.user_id, match.tutor.user_id):
            return HttpResponseForbidden()
        now = timezone.now()
        if match.end_at is None or match.end_at > now:
            match.end_at = now
            match.save(update_fields=['end_at'])
        if not match.started_at:
            match.request.status = 'cancelled'
            match.request.save(update_fields=['status'])
    settle_points(match.pk)
    TutorProfile.objects.filter(pk=match.tutor.pk).update(is_online=False)
    return JsonResponse({'ok': True, 'connected': bool(match.started_at)})


@login_required
def lesson_rating(request, match_id: int):
    match = get_object_or_404(
        QuickLessonMatch.objects.select_related(
            "request__student__user",
            "request__language",
            "tutor__user",
        ),
        id=match_id,
        request__student__user=request.user,
    )

    if not completed_lessons().filter(pk=match.pk).exists():
        return redirect('create_request')
    # Opened from the lesson history: go back there afterwards.
    from django.utils.http import url_has_allowed_host_and_scheme
    back = request.POST.get('next') or request.GET.get('next') or ''
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        back = reverse('create_request')
    if request.method == "POST":
        try:
            rating = int(request.POST.get("rating", 0))
        except ValueError:
            rating = 0

        updates = {}
        if "private_note" in request.POST:
            updates["student_private_note"] = request.POST["private_note"].strip()[:1000]
        if 1 <= rating <= 5:
            feedback = request.POST.get("feedback", "").strip()[:500]
            updates.update(
                student_rating=rating,
                student_rated_at=timezone.now(),
                student_feedback=feedback,
            )
        if updates:
            QuickLessonMatch.objects.filter(pk=match.pk).update(**updates)
        return redirect(back)

    return render(request, "core/lesson_rating.html", {"match": match, "back_url": back, "learning_progress": learning_progress(request.user, match.request.language.code), "full_lesson": (match.end_at-match.started_at).total_seconds() >= 295})


def _is_admin(user):
    return user.is_staff or getattr(getattr(user, 'userprofile', None), 'role', None) == 'Admin'


@login_required
def lesson_note(request, match_id: int):
    """講師がレッスン後にConversation Noteを書くページ。
    Admin can also write it for any lesson, on behalf of a tutor who forgot."""
    on_behalf = _is_admin(request.user)
    owner = {} if on_behalf else {'tutor__user': request.user}
    match = get_object_or_404(
        QuickLessonMatch.objects.select_related(
            "request__student__user",
            "request__student",
            "request__language",
            "tutor__user",
            "tutor",
        ),
        id=match_id,
        **owner,
    )
    on_behalf = on_behalf and match.tutor.user_id != request.user.pk
    student = match.request.student
    tutor = match.tutor

    form = ConversationNoteForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            QuickLessonMatch.objects.select_for_update().get(pk=match.pk)
            saved_note = ConversationNote.objects.filter(match=match, tutor=tutor).order_by("-created_at").first()
            if saved_note is None:
                saved_note = ConversationNote.objects.create(
                    student=student, tutor=tutor, match=match,
                    note=data['talked_about'], talked_about=data['talked_about'],
                    learner_level=data['learner_level'], next_conversation=data['next_conversation'],
                    conversation_not_held=data['conversation_not_held'],
                    questions_status='retired',
                )
        if on_behalf:
            return redirect("admin_match_lesson_records", match_id=match.pk)
        return redirect("tutor_dashboard")

    previous_notes = ConversationNote.objects.filter(
        student=student,
        match__request__language=match.request.language,
    ).select_related('tutor__user').order_by("-created_at")[:10]

    return render(request, "core/lesson_note.html", {
        "match": match,
        "previous_notes": previous_notes,
        "form": form,
        "on_behalf": on_behalf,
    })


def _participant_match(request, match_id):
    match = get_object_or_404(QuickLessonMatch.objects.select_related('request__student', 'request__language', 'tutor'), id=match_id)
    if request.user.pk == match.request.student.user_id:
        return match, 'student'
    if request.user.pk == match.tutor.user_id:
        return match, 'tutor'
    return match, None


@login_required
def lesson_continue_options(request, match_id: int):
    """What the student can do when the lesson is almost over."""
    from django.utils.translation import gettext
    from core.services.lesson_continuation import can_pay, waiting_tutors
    match, role = _participant_match(request, match_id)
    if role != 'student':
        return HttpResponseForbidden()
    tutors = waiting_tutors(match)
    for tutor in tutors:
        tutor['note'] = (gettext('Previous conversations: %(count)s') % {'count': tutor['previous']}
                         if tutor['previous'] else gettext('First time'))
    return JsonResponse({
        'can_pay': can_pay(match),
        'other_tutors': len(tutors),
        'tutors': tutors,
        'extension_pending': bool(match.extension_requested_at),
    })


@login_required
@require_POST
def lesson_extend(request, match_id: int):
    """Student asks for five more minutes; the tutor accepts or declines."""
    from core.services import lesson_continuation as cont
    match, role = _participant_match(request, match_id)
    if role is None:
        return HttpResponseForbidden()
    action = request.POST.get('action', 'request')
    if role == 'student' and action == 'request':
        if not cont.request_extension(match.pk):
            return JsonResponse({'ok': False}, status=409)
        cont.broadcast(match.pk, {'type': 'extend_request'})
        return JsonResponse({'ok': True})
    if role == 'tutor' and action == 'accept':
        end_at = cont.accept_extension(match.pk)
        if end_at is None:
            return JsonResponse({'ok': False}, status=409)
        cont.broadcast(match.pk, {'type': 'timer_extend', 'end_at': end_at.isoformat()})
        return JsonResponse({'ok': True, 'end_at': end_at.isoformat()})
    if role == 'tutor' and action == 'decline':
        cont.decline_extension(match.pk)
        cont.broadcast(match.pk, {'type': 'extend_declined'})
        return JsonResponse({'ok': True})
    return JsonResponse({'ok': False}, status=400)


@login_required
@require_POST
def lesson_next_tutor(request, match_id: int):
    """End this call and go straight to another free tutor in the same language."""
    from core.services import lesson_continuation as cont
    match, role = _participant_match(request, match_id)
    if role != 'student':
        return HttpResponseForbidden()
    try:
        tutor_id = int(request.POST['tutor_id']) if request.POST.get('tutor_id') else None
    except ValueError:
        return JsonResponse({'ok': False}, status=400)
    new_request = cont.move_to_next_tutor(match.pk, tutor_id=tutor_id)
    if new_request is None:
        return JsonResponse({'ok': False}, status=409)
    cont.broadcast(match.pk, {'type': 'partner_moved_on'})
    return JsonResponse({'ok': True, 'url': reverse('request_detail', args=[new_request.pk])})
