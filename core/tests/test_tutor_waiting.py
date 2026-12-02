from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from core.models import LessonLanguage, PointBalance, StudentProfile, TutorProfile


class TutorWaitingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('both-roles')
        now = timezone.now()
        self.tutor = TutorProfile.objects.create(user=self.user, is_online=True, online_since=now, last_ping_at=now)
        self.language = LessonLanguage.objects.create(code='en', name='English')
        self.tutor.languages.add(self.language)
        StudentProfile.objects.create(user=self.user)
        self.client.force_login(self.user)

    def test_viewing_the_student_page_keeps_a_waiting_tutor_online(self):
        self.client.get(reverse('create_request'))
        self.tutor.refresh_from_db()
        self.assertTrue(self.tutor.is_online)
        self.assertIsNotNone(self.tutor.online_since)
        self.assertFalse(self.client.get(reverse('tutor_match_status')).json()['auto_offlined'])

    def test_requesting_a_lesson_as_a_student_ends_tutor_availability(self):
        PointBalance.objects.create(user=self.user, student_balance=0)
        self.client.post(reverse('create_request'), {'language_id': self.language.pk})
        self.tutor.refresh_from_db()
        self.assertFalse(self.tutor.is_online)
        self.assertIsNone(self.tutor.online_since)

    def test_online_dashboard_asks_to_stay_open_and_keeps_the_screen_awake(self):
        page = self.client.get(reverse('tutor_dashboard'))
        self.assertContains(page, 'class="tdx-stay"')
        self.assertContains(page, 'navigator.wakeLock.request("screen")')
        TutorProfile.objects.filter(pk=self.tutor.pk).update(is_online=False, online_since=None)
        self.assertNotContains(self.client.get(reverse('tutor_dashboard')), 'class="tdx-stay"')
