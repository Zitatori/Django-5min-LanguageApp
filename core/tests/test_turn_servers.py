import io
import json
from unittest.mock import patch
from urllib.error import HTTPError

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.services.turn import FALLBACK_ICE_SERVERS, ice_servers
from core.tests.test_call_lifecycle import CallFixture

CLOUDFLARE_REPLY = {'iceServers': [
    {'urls': ['stun:stun.cloudflare.com:3478', 'stun:stun.cloudflare.com:53']},
    {'urls': ['turn:turn.cloudflare.com:3478?transport=udp', 'turn:turn.cloudflare.com:53?transport=udp',
              'turns:turn.cloudflare.com:5349?transport=tcp', 'turns:turn.cloudflare.com:443?transport=tcp'],
     'username': 'short-user', 'credential': 'short-pass'},
]}


def reply(body):
    return io.BytesIO(json.dumps(body).encode())


class IceServerTests(SimpleTestCase):
    def test_without_cloudflare_settings_the_public_relay_is_used(self):
        with override_settings(CLOUDFLARE_TURN_KEY_ID='', CLOUDFLARE_TURN_API_TOKEN=''), \
                patch('core.services.turn.urlopen') as call:
            self.assertEqual(ice_servers(), FALLBACK_ICE_SERVERS)
        call.assert_not_called()

    @override_settings(CLOUDFLARE_TURN_KEY_ID='key-id', CLOUDFLARE_TURN_API_TOKEN='long-term-token')
    def test_short_lived_credentials_are_requested_and_port_53_dropped(self):
        with patch('core.services.turn.urlopen', return_value=reply(CLOUDFLARE_REPLY)) as call:
            servers = ice_servers(label='match-7')
        request = call.call_args.args[0]
        self.assertEqual(request.full_url,
                         'https://rtc.live.cloudflare.com/v1/turn/keys/key-id/credentials/generate-ice-servers')
        self.assertEqual(request.get_header('Authorization'), 'Bearer long-term-token')
        self.assertEqual(json.loads(request.data), {'ttl': 14400, 'customIdentifier': 'match-7'})
        self.assertEqual(servers, [
            {'urls': ['stun:stun.cloudflare.com:3478']},
            {'urls': ['turn:turn.cloudflare.com:3478?transport=udp', 'turns:turn.cloudflare.com:5349?transport=tcp',
                      'turns:turn.cloudflare.com:443?transport=tcp'],
             'username': 'short-user', 'credential': 'short-pass'},
        ])

    @override_settings(CLOUDFLARE_TURN_KEY_ID='key-id', CLOUDFLARE_TURN_API_TOKEN='long-term-token')
    def test_cloudflare_failure_falls_back_without_logging_secrets(self):
        error = HTTPError('https://rtc.live.cloudflare.com', 401, 'no', {}, io.BytesIO(b'{"error":"bad token"}'))
        for failure in (error, reply({'iceServers': [{'urls': ['stun:stun.cloudflare.com:3478']}]})):
            side = {'side_effect': failure} if isinstance(failure, Exception) else {'return_value': failure}
            with patch('core.services.turn.urlopen', **side), self.assertLogs('core.services.turn', 'WARNING') as logs:
                self.assertEqual(ice_servers(), FALLBACK_ICE_SERVERS)
            self.assertNotIn('long-term-token', logs.output[0])


class LessonRoomIceTests(CallFixture, TestCase):
    @override_settings(CLOUDFLARE_TURN_KEY_ID='key-id', CLOUDFLARE_TURN_API_TOKEN='long-term-token')
    def test_room_gets_short_lived_credentials_but_never_the_key(self):
        self.client.force_login(self.student.user)
        with patch('core.services.turn.urlopen', return_value=reply(CLOUDFLARE_REPLY)):
            page = self.client.get(reverse('lesson_room', args=[self.match.pk]))
        self.assertContains(page, 'id="ice-servers"')
        self.assertContains(page, 'short-pass')
        self.assertNotContains(page, 'long-term-token')
        self.assertNotContains(page, 'key-id')
        self.assertNotContains(page, 'openrelayproject')


class PastedKeyTests(SimpleTestCase):
    @override_settings(CLOUDFLARE_TURN_KEY_ID=' key-id\n', CLOUDFLARE_TURN_API_TOKEN='long-term-token\n')
    def test_whitespace_around_pasted_values_is_ignored(self):
        with patch('core.services.turn.urlopen', return_value=reply(CLOUDFLARE_REPLY)) as call:
            servers = ice_servers()
        request = call.call_args.args[0]
        self.assertIn('/keys/key-id/credentials/', request.full_url)
        self.assertEqual(request.get_header('Authorization'), 'Bearer long-term-token')
        self.assertNotEqual(servers, FALLBACK_ICE_SERVERS)
