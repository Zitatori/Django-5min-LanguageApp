from datetime import timedelta
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from core.models import (TutorProfile, PointBalance, PointTransaction, GoldMembership,
                         QuickLessonMatch, QuickLessonRequest)
from core.services.lesson_lifecycle import settle_points
from core.tests.test_call_lifecycle import CallFixture


class ContinuationFixture(CallFixture):
    def setUp(self):
        super().setUp()
        self.connected(270)  # 4:30 into the lesson, already settled
        self.match.end_at = timezone.now()+timedelta(seconds=30)
        self.match.save()
        settle_points(self.match.pk)
        self.balance.refresh_from_db()

    def other_tutor(self, name='other-tutor'):
        now = timezone.now()
        tutor = TutorProfile.objects.create(user=User.objects.create_user(name), is_online=True, online_since=now, last_ping_at=now)
        tutor.languages.add(self.language)
        return tutor


class ExtensionTests(ContinuationFixture, TestCase):
    def extend(self, user, action):
        self.client.force_login(user)
        return self.client.post(reverse('lesson_extend', args=[self.match.pk]), {'action': action})

    def test_student_asks_tutor_accepts_and_one_point_moves(self):
        before_end = QuickLessonMatch.objects.get(pk=self.match.pk).end_at
        self.assertEqual(self.extend(self.student.user, 'request').status_code, 200)
        self.assertEqual(self.extend(self.tutor.user, 'accept').status_code, 200)
        self.match.refresh_from_db()
        self.assertEqual(self.match.end_at-before_end, timedelta(minutes=5))
        self.assertEqual(self.match.extension_count, 1)
        self.assertIsNone(self.match.extension_requested_at)
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.student_balance, 0)
        self.assertEqual(PointBalance.objects.get(user=self.tutor.user).teacher_balance, 2)
        self.assertEqual(PointTransaction.objects.filter(note='extension 1').count(), 2)
        # A second accept without a new request does nothing.
        self.assertEqual(self.extend(self.tutor.user, 'accept').status_code, 409)

    def test_point_history_labels_extensions(self):
        self.extend(self.student.user, 'request')
        self.extend(self.tutor.user, 'accept')
        for user, labels in ((self.student.user, ('延長（生徒）', 'Lesson extension (Student)')),
                             (self.tutor.user, ('延長（講師）', 'Lesson extension (Tutor)'))):
            self.client.force_login(user)
            page = self.client.get(reverse('profile')).content.decode()
            self.assertTrue(any(label in page for label in labels), user)

    def test_tutor_cannot_accept_without_request_and_student_cannot_accept(self):
        self.assertEqual(self.extend(self.tutor.user, 'accept').status_code, 409)
        self.extend(self.student.user, 'request')
        self.assertEqual(self.extend(self.student.user, 'accept').status_code, 400)

    def test_decline_keeps_end_and_points(self):
        self.extend(self.student.user, 'request')
        self.assertEqual(self.extend(self.tutor.user, 'decline').status_code, 200)
        self.match.refresh_from_db()
        self.assertIsNone(self.match.extension_requested_at)
        self.assertEqual(self.match.extension_count, 0)
        self.assertEqual(PointTransaction.objects.filter(note__startswith='extension').count(), 0)

    def test_no_points_means_no_extension_but_gold_is_free(self):
        self.balance.student_balance = 0
        self.balance.save()
        self.assertEqual(self.extend(self.student.user, 'request').status_code, 409)
        GoldMembership.objects.create(user=self.student.user, expires_at=timezone.now()+timedelta(days=1))
        self.assertEqual(self.extend(self.student.user, 'request').status_code, 200)
        self.assertEqual(self.extend(self.tutor.user, 'accept').status_code, 200)
        self.assertFalse(PointTransaction.objects.filter(user=self.student.user, note='extension 1').exists())

    def test_finished_lesson_cannot_be_extended(self):
        self.match.end_at = timezone.now()-timedelta(seconds=1)
        self.match.save()
        self.assertEqual(self.extend(self.student.user, 'request').status_code, 409)

    def test_extension_never_blocks_the_base_settlement(self):
        PointTransaction.objects.all().delete()
        QuickLessonMatch.objects.filter(pk=self.match.pk).update(points_settled_at=None)
        self.balance.student_balance = 3
        self.balance.save()
        self.extend(self.student.user, 'request')
        self.extend(self.tutor.user, 'accept')
        self.match.refresh_from_db()
        self.match.student_media_at = self.match.tutor_media_at = timezone.now()
        self.match.save()
        self.assertTrue(settle_points(self.match.pk))
        self.assertEqual(PointTransaction.objects.filter(user=self.student.user).count(), 2)

    def test_outsider_is_forbidden(self):
        self.assertEqual(self.extend(User.objects.create_user('outsider'), 'request').status_code, 403)


class NextTutorTests(ContinuationFixture, TestCase):
    def test_options_count_only_other_free_tutors(self):
        self.client.force_login(self.student.user)
        url = reverse('lesson_continue_options', args=[self.match.pk])
        self.assertEqual(self.client.get(url).json()['other_tutors'], 0)
        self.other_tutor()
        data = self.client.get(url).json()
        self.assertEqual(data['other_tutors'], 1)
        self.assertTrue(data['can_pay'])
        self.client.force_login(self.tutor.user)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_moves_to_another_tutor_and_ends_this_call(self):
        other = self.other_tutor()
        self.client.force_login(self.student.user)
        response = self.client.post(reverse('lesson_next_tutor', args=[self.match.pk]))
        self.assertEqual(response.status_code, 200)
        new_request = QuickLessonRequest.objects.exclude(pk=self.request.pk).get()
        self.assertEqual(response.json()['url'], reverse('request_detail', args=[new_request.pk]))
        self.assertEqual(new_request.quicklessonmatch.tutor, other)
        self.assertEqual(new_request.language, self.language)
        self.match.refresh_from_db()
        self.assertLessEqual(self.match.end_at, timezone.now())

    def test_nobody_free_keeps_the_lesson_running(self):
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.post(reverse('lesson_next_tutor', args=[self.match.pk])).status_code, 409)
        self.match.refresh_from_db()
        self.assertGreater(self.match.end_at, timezone.now())
        self.assertEqual(QuickLessonRequest.objects.count(), 1)

    def test_next_tutor_is_called_into_the_new_room_with_the_student(self):
        other = self.other_tutor()
        self.client.force_login(self.student.user)
        detail = self.client.post(reverse('lesson_next_tutor', args=[self.match.pk])).json()['url']
        new_match = QuickLessonMatch.objects.get(tutor=other)
        room = reverse('lesson_room', args=[new_match.pk])
        self.assertContains(self.client.get(detail), room)
        self.assertEqual(self.client.get(room).status_code, 200)
        self.client.force_login(other.user)
        self.assertEqual(self.client.get(reverse('tutor_match_status')).json(), {'matched': True, 'room_url': room})
        self.assertEqual(self.client.get(room).status_code, 200)
        # The tutor the student left is not called back into the old room.
        self.client.force_login(self.tutor.user)
        self.assertFalse(self.client.get(reverse('tutor_match_status')).json()['matched'])

    def test_a_press_in_the_last_second_still_moves_within_the_grace(self):
        self.other_tutor()
        ended = timezone.now()-timedelta(seconds=3)
        QuickLessonMatch.objects.filter(pk=self.match.pk).update(end_at=ended)
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.post(reverse('lesson_next_tutor', args=[self.match.pk])).status_code, 200)
        self.match.refresh_from_db()
        self.assertEqual(self.match.end_at, ended)

    def test_a_lesson_long_over_cannot_move(self):
        self.other_tutor()
        QuickLessonMatch.objects.filter(pk=self.match.pk).update(end_at=timezone.now()-timedelta(seconds=30))
        self.client.force_login(self.student.user)
        self.assertEqual(self.client.post(reverse('lesson_next_tutor', args=[self.match.pk])).status_code, 409)

    def test_options_list_each_waiting_tutor_longest_waiting_first(self):
        later = self.other_tutor('later-tutor')
        first = self.other_tutor('first-tutor')
        TutorProfile.objects.filter(pk=first.pk).update(online_since=timezone.now()-timedelta(minutes=5))
        self.client.force_login(self.student.user)
        data = self.client.get(reverse('lesson_continue_options', args=[self.match.pk])).json()
        self.assertEqual([t['id'] for t in data['tutors']], [first.pk, later.pk])
        self.assertEqual(data['tutors'][0]['name'], 'first-tutor')
        self.assertIn(data['tutors'][0]['note'], ('First time', '初めて'))

    def test_student_picks_a_tutor_from_the_list(self):
        self.other_tutor('not-picked')
        picked = self.other_tutor('picked')
        self.client.force_login(self.student.user)
        response = self.client.post(reverse('lesson_next_tutor', args=[self.match.pk]), {'tutor_id': picked.pk})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(QuickLessonMatch.objects.filter(tutor=picked).exists())

    def test_a_tutor_taken_meanwhile_keeps_the_lesson_running(self):
        taken = self.other_tutor()
        TutorProfile.objects.filter(pk=taken.pk).update(is_online=False)
        self.client.force_login(self.student.user)
        response = self.client.post(reverse('lesson_next_tutor', args=[self.match.pk]), {'tutor_id': taken.pk})
        self.assertEqual(response.status_code, 409)
        self.match.refresh_from_db()
        self.assertGreater(self.match.end_at, timezone.now())

    def test_room_sends_the_student_back_to_lessons_not_to_the_rating_page(self):
        self.client.force_login(self.student.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertEqual(page.context['after_lesson_url'], reverse('create_request'))
        self.assertContains(page, 'new URLSearchParams')

    def test_only_the_tutor_left_behind_ends_the_call_when_the_student_moves_on(self):
        # The move is broadcast to the whole room, the student included.
        self.client.force_login(self.student.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'if (false && timerStarted) endLesson("partner_moved_on")')
        self.client.force_login(self.tutor.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'if (true && timerStarted) endLesson("partner_moved_on")')

    def test_picking_a_tutor_waits_for_the_end_of_this_lesson(self):
        self.client.force_login(self.student.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'btn.addEventListener("click", () => queueTutor(t));')
        self.assertContains(page, 'if (queuedTutor && !movingOn) moveTo(queuedTutor.id)')
        self.assertContains(page, 'id="next-queued-cancel"')

    def test_any_free_tutor_is_taken_when_the_picked_one_is_gone(self):
        other = self.other_tutor()
        self.client.force_login(self.student.user)
        response = self.client.post(reverse('lesson_next_tutor', args=[self.match.pk]), {'any': '1'})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(QuickLessonMatch.objects.filter(tutor=other).exists())

    def test_timer_counts_from_server_seconds_not_the_device_clock(self):
        # A device clock running fast must not end the lesson early for both.
        self.client.force_login(self.tutor.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'timerTarget = Date.now() + (seconds * 1000);')
        self.assertContains(page, 'timerTarget = Date.parse(data.end_at) - clockSkew;')
        self.assertNotContains(page, 'timerTarget = endAt ? Date.parse(endAt)')

    def test_room_shows_continue_buttons_to_student_and_answer_buttons_to_tutor(self):
        self.client.force_login(self.student.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'id="extend-btn"')
        self.assertNotContains(page, 'id="extend-accept"')
        self.client.force_login(self.tutor.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'id="extend-accept"')
        self.assertNotContains(page, 'id="extend-btn"')


class AdminExtensionCountTests(ContinuationFixture, TestCase):
    def test_match_history_shows_how_many_times_a_lesson_was_extended(self):
        self.match.end_at = timezone.now()-timedelta(seconds=5)
        self.match.extension_count = 2
        self.match.save()
        self.client.force_login(User.objects.create_user('history-admin', is_staff=True))
        page = self.client.get(reverse('admin_dashboard'))
        self.assertContains(page, '<th>Extended</th>', html=True)
        self.assertContains(page, '<td class="match-extended"><strong>⏱ 2×</strong></td>', html=True)
        self.match.extension_count = 0
        self.match.save()
        page = self.client.get(reverse('admin_dashboard'))
        self.assertNotContains(page, '⏱ 0×')
