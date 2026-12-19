from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import LessonLanguage, StudentProfile


class AdminLearningLanguagesTests(TestCase):
    def test_user_list_shows_the_languages_a_student_signed_up_to_learn(self):
        french = LessonLanguage.objects.create(code='fr', name='French')
        spanish = LessonLanguage.objects.create(code='es', name='Spanish')
        student = StudentProfile.objects.create(user=User.objects.create_user('learner'))
        student.learning_languages.set([french, spanish])
        User.objects.create_user('no-profile')  # a user without a student profile still renders
        self.client.force_login(User.objects.create_user('admin-viewer', is_staff=True))

        page = self.client.get(reverse('admin_dashboard'))

        self.assertContains(page, '<th>Learning</th>', html=True)
        self.assertContains(page, '<td class="user-learning"><span class="lang-tag tag-fr">French</span>'
                                  '<span class="lang-tag tag-es">Spanish</span></td>', html=True)
        self.assertContains(page, '<td class="user-learning"><span class="pt-none">—</span></td>', html=True)

    def test_user_list_shows_the_whole_email(self):
        User.objects.create_user('long-mail', email='someone.with.a.long.address@example-mail.com')
        self.client.force_login(User.objects.create_user('admin-viewer', is_staff=True))

        page = self.client.get(reverse('admin_dashboard')).content.decode()

        cell = page[page.index('someone.with.a.long.address@example-mail.com') - 200:page.index('someone.with.a.long.address')]
        self.assertIn('class="user-email"', cell)
        self.assertNotIn('ellipsis', cell)
