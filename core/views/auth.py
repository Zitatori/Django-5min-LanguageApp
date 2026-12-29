from django.db import transaction
from django.core import signing
from django.contrib.auth.models import User
from django.contrib.auth import login
from django.shortcuts import redirect, render

from core.forms import SignupForm
from core.models import StudentProfile, TutorProfile, UserProfile, LessonLanguage
from core.models import PointBalance, PointTransaction

SIGNUP_BONUS_POINTS = 2
# Invitation links for outside channels: /signup/?from=<key>. The admin user list
# shows the label as the user's referral source.
SIGNUP_CHANNELS = {'crowdworks': 'CrowdWorks'}


@transaction.atomic
def signup(request):
    token = request.GET.get('ref') or request.session.get('referral_token')
    referrer = None
    if token:
        try:
            referrer = User.objects.filter(pk=signing.loads(token, salt='referral-link')).first()
        except (signing.BadSignature, ValueError, TypeError):
            pass
        if referrer:
            request.session['referral_token'] = token
    channel = SIGNUP_CHANNELS.get((request.GET.get('from') or '').lower()) or request.session.get('signup_channel')
    if channel in SIGNUP_CHANNELS.values():
        request.session['signup_channel'] = channel
    else:
        channel = None

    if request.method == "POST":
        form = SignupForm(request.POST)

        if form.is_valid():
            user = form.save()

            student, _ = StudentProfile.objects.get_or_create(user=user)
            language_names = {'ja': 'Japanese', 'en': 'English', 'fr': 'French', 'es': 'Spanish'}
            student.learning_languages.set([
                LessonLanguage.objects.get_or_create(code=code, defaults={'name': language_names[code]})[0]
                for code in form.cleaned_data['learning_languages']
            ])

            referral = referrer.username if referrer else form.cleaned_data.get("referral_source", "").strip()
            if channel and not referrer:
                referral = (channel if referral in ("", channel) else f"{channel} / {referral}")[:300]
            profile, _ = UserProfile.objects.get_or_create(user=user)
            if referral:
                profile.referral_source = referral
                profile.save()

            wants_to_teach = request.POST.get("wants_to_teach")

            if wants_to_teach:
                TutorProfile.objects.get_or_create(user=user)
                # 言語はサインアップ後に管理者が設定

            # 新規ユーザーにサインアップボーナスを付与
            PointBalance.objects.create(user=user, student_balance=SIGNUP_BONUS_POINTS)
            PointTransaction.objects.create(
                user=user,
                amount=SIGNUP_BONUS_POINTS,
                transaction_type=PointTransaction.TYPE_SIGNUP_BONUS,
                note="Welcome bonus",
            )

            request.session.pop('referral_token', None)
            request.session.pop('signup_channel', None)
            login(request, user)
            # One-time marker consumed by the first authenticated home response.
            request.session["ql_signup_completed"] = True
            return redirect("home")
    else:
        form = SignupForm(initial={"referral_source": (referrer.first_name or referrer.username) if referrer else ""})

    return render(request, "registration/signup.html", {
        "form": form,
        "signup_bonus": SIGNUP_BONUS_POINTS,
    })
