from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import ConversationNote, UserProfile
from core.tests.test_call_lifecycle import CallFixture

NOTE = {'learner_level': 'A2', 'talked_about': 'Weekend plans', 'next_conversation': 'Food'}


class AdminWritesTutorNoteTests(CallFixture, TestCase):
    def setUp(self):
        super().setUp()
        self.connected()
        self.url = reverse('lesson_note', args=[self.match.pk])
        self.admin = User.objects.create_user('note-admin', is_staff=True)

    def test_admin_saves_the_note_as_the_lessons_tutor(self):
        self.client.force_login(self.admin)
        page = self.client.get(self.url)
        self.assertContains(page, 'class="card nt-on-behalf"')

        response = self.client.post(self.url, NOTE)

        self.assertRedirects(response, reverse('admin_match_lesson_records', args=[self.match.pk]),
                             fetch_redirect_response=False)
        note = ConversationNote.objects.get(match=self.match)
        self.assertEqual(note.tutor, self.tutor)
        self.assertEqual(note.student, self.student)
        self.assertEqual(note.talked_about, 'Weekend plans')

    def test_admin_role_without_staff_flag_can_write_too(self):
        user = User.objects.create_user('role-admin')
        UserProfile.objects.update_or_create(user=user, defaults={'role': 'Admin'})
        self.client.force_login(user)
        self.client.post(self.url, NOTE)
        self.assertTrue(ConversationNote.objects.filter(match=self.match, tutor=self.tutor).exists())

    def test_an_existing_note_is_never_duplicated(self):
        self.client.force_login(self.tutor.user)
        self.client.post(self.url, NOTE)
        self.client.force_login(self.admin)
        self.client.post(self.url, dict(NOTE, talked_about='Something else'))
        self.assertEqual(ConversationNote.objects.filter(match=self.match).count(), 1)

    def test_other_tutors_and_students_still_cannot_write_it(self):
        for user in (User.objects.create_user('other-tutor'), self.student.user):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_the_lessons_own_tutor_still_returns_to_their_dashboard(self):
        self.client.force_login(self.tutor.user)
        response = self.client.post(self.url, NOTE)
        self.assertRedirects(response, reverse('tutor_dashboard'), fetch_redirect_response=False)
        self.assertNotContains(self.client.get(self.url), 'class="card nt-on-behalf"')

    def test_records_page_links_lessons_without_a_note(self):
        self.client.force_login(self.admin)
        records = reverse('admin_match_lesson_records', args=[self.match.pk])
        self.assertContains(self.client.get(records), f'href="{self.url}"')
        self.client.post(self.url, NOTE)
        self.assertNotContains(self.client.get(records), f'href="{self.url}"')
