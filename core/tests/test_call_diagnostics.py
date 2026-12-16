import json

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.services.call_diagnostics import device_summary, log_call_diagnostics
from core.tests.test_call_lifecycle import CallFixture

FAILED = {
    'outcome': 'failed', 'role': 'tutor', 'relay_configured': 'cloudflare', 'ws': 'open', 'media': 'ok',
    'sent': {'join': 2, 'offer': 1, 'ice-candidate': 6}, 'local': {'host': 2, 'srflx': 1, 'relay': 3},
    'remote': {}, 'ice': ['new', 'checking', 'failed'], 'pc': ['connecting', 'failed'],
    'seconds': 25, 'reconnects': 3,
    'ua': 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Line/14.0.0',
}


class CallDiagnosticsLineTests(SimpleTestCase):
    def test_failure_line_shows_where_the_call_stopped(self):
        with self.assertLogs('core.services.call_diagnostics', 'WARNING') as logs:
            log_call_diagnostics(7, FAILED)
        line = logs.output[0]
        for part in ('match=7', 'outcome=failed', 'role=tutor', 'device=iPhone/LINE-in-app', 'relay=cloudflare',
                     'media=ok', 'sent=ice-candidate=6,join=2,offer=1', 'local=host=2,relay=3,srflx=1',
                     'remote=0', 'ice=new>checking>failed', 'pc=connecting>failed', 'reconnects=3'):
            self.assertIn(part, line)

    def test_free_text_never_reaches_the_log(self):
        hostile = dict(FAILED, media='Aiko camera\nFAKE LOG', role='admin', ice=['failed; drop table'],
                       sent={'Aiko': 3, 'join': 'many'}, local={'host': True}, seconds='soon',
                       pair={'local': '192.168.1.4'})
        line = log_call_diagnostics(7, hostile)
        self.assertNotIn('Aiko', line)
        self.assertNotIn('\n', line)
        self.assertNotIn('192.168', line)
        self.assertIn('media=-', line)
        self.assertIn('role=other', line)
        self.assertIn('ice=-', line)
        self.assertIn('sent=0', line)
        self.assertIn('local=0', line)
        self.assertIn('seconds=-', line)

    def test_device_summary(self):
        self.assertEqual(device_summary('Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36 Edg/131.0'), 'Windows/Edge')
        self.assertEqual(device_summary('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.0 Safari/605.1.15'), 'Mac/Safari')
        self.assertEqual(device_summary(None), 'other/other')


class CallDiagnosticsEndpointTests(CallFixture, TestCase):
    def post(self, body):
        return self.client.post(reverse('lesson_call_diag', args=[self.match.pk]), body, content_type='application/json')

    def test_participant_report_is_logged(self):
        self.client.force_login(self.tutor.user)
        with self.assertLogs('core.services.call_diagnostics', 'WARNING') as logs:
            self.assertEqual(self.post(json.dumps(FAILED)).status_code, 200)
        self.assertIn(f'match={self.match.pk} outcome=failed', logs.output[0])

    def test_outsiders_and_bad_bodies_are_refused(self):
        self.client.force_login(User.objects.create_user('someone-else'))
        self.assertEqual(self.post(json.dumps(FAILED)).status_code, 403)
        self.client.force_login(self.student.user)
        self.assertEqual(self.post('not json').status_code, 400)
        self.assertEqual(self.post('[1]').status_code, 400)
        self.assertEqual(self.post(json.dumps({'ua': 'x' * 5000})).status_code, 413)

    def test_lesson_room_reports_to_the_endpoint(self):
        self.client.force_login(self.student.user)
        page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, reverse('lesson_call_diag', args=[self.match.pk]))
        self.assertContains(page, "reportDiag('failed')")
        self.assertContains(page, '}, 60000);')
