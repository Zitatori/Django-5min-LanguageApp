from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from core.models import UpcomingSession
from core.views.home import _session_display

JST = ZoneInfo('Asia/Tokyo')
CET = ZoneInfo('Europe/Zurich')


class SessionTimeTests(TestCase):
    def session(self, start, minutes=60):
        return UpcomingSession.objects.create(start_time=start, end_time=start+timedelta(minutes=minutes), is_published=True)

    def test_swiss_time_leads_and_japan_shows_its_date_when_a_day_ahead(self):
        # Wednesday 2 December 16:00 in Switzerland is Thursday 3 December 00:00 in Japan.
        shown = _session_display(self.session(datetime(2026, 12, 2, 16, 0, tzinfo=CET)))
        self.assertEqual((shown['cet_date'].day, shown['cet_time'], shown['cet_end_time']), (2, '16:00', '17:00'))
        self.assertTrue(shown['jst_other_day'])
        self.assertEqual((shown['jst_date'].day, shown['jst_time']), (3, '00:00'))

    def test_same_day_needs_no_extra_date(self):
        shown = _session_display(self.session(datetime(2026, 12, 2, 9, 0, tzinfo=CET)))
        self.assertFalse(shown['jst_other_day'])
        self.assertFalse(shown['cet_end_next_day'])

    def test_an_end_after_midnight_is_marked_next_day(self):
        shown = _session_display(self.session(datetime(2026, 12, 2, 23, 30, tzinfo=CET)))
        self.assertEqual((shown['cet_time'], shown['cet_end_time']), ('23:30', '00:30'))
        self.assertTrue(shown['cet_end_next_day'])

    def test_home_puts_japan_time_and_date_in_brackets(self):
        day = (timezone.now().astimezone(CET) + timedelta(days=2)).date()
        start = datetime(day.year, day.month, day.day, 16, 0, tzinfo=CET)
        self.session(start)
        jst = start.astimezone(JST)
        page = self.client.get(reverse('home'), HTTP_ACCEPT_LANGUAGE='ja').content.decode()
        self.assertIn('16:00–17:00', page)
        self.assertIn('(日本時間 {}/{}（'.format(jst.month, jst.day), page)
        self.assertIn('スイス時間', page)
