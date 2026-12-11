import io
import json
import socket
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.test import SimpleTestCase, override_settings

from core.services.openai_errors import describe_failure
from core.services.study_notes import StudyGenerationError, request_structured


def http_error(status, body):
    return HTTPError('https://api.openai.com/v1/responses', status, 'error', {}, io.BytesIO(body))


class DescribeFailureTests(SimpleTestCase):
    def test_out_of_credit_shows_status_type_and_code(self):
        body = json.dumps({'error': {'message': 'You exceeded your current quota sk-secret',
                                     'type': 'insufficient_quota', 'code': 'insufficient_quota'}}).encode()
        text = describe_failure(http_error(429, body))
        self.assertEqual(text, 'http_status=429 type=insufficient_quota code=insufficient_quota')
        self.assertNotIn('secret', text)

    def test_bad_key_and_unreadable_body(self):
        body = json.dumps({'error': {'type': 'invalid_request_error', 'code': 'invalid_api_key'}}).encode()
        self.assertEqual(describe_failure(http_error(401, body)),
                         'http_status=401 type=invalid_request_error code=invalid_api_key')
        self.assertEqual(describe_failure(http_error(500, b'<html>oops</html>')), 'http_status=500 type=- code=-')

    def test_free_text_in_type_is_not_logged(self):
        body = json.dumps({'error': {'type': 'student said: hello there', 'code': None}}).encode()
        self.assertEqual(describe_failure(http_error(400, body)), 'http_status=400 type=- code=-')

    def test_timeout_network_and_bad_response(self):
        self.assertEqual(describe_failure(socket.timeout()), 'timeout')
        self.assertEqual(describe_failure(URLError(socket.timeout())), 'timeout')
        self.assertEqual(describe_failure(URLError('no route')), 'network_error')
        self.assertEqual(describe_failure(ValueError('Incomplete response: max_output_tokens')),
                         'invalid_response (ValueError: Incomplete response: max_output_tokens)')
        self.assertEqual(describe_failure(KeyError('quiz')), 'invalid_response (KeyError: -)')
        self.assertEqual(describe_failure(ValueError("invalid literal: 'my name is Aiko'")),
                         'invalid_response (ValueError: -)')


@override_settings(OPENAI_API_KEY='test-key')
class StudyNotesLogTests(SimpleTestCase):
    def test_failure_log_names_the_reason(self):
        body = json.dumps({'error': {'type': 'insufficient_quota', 'code': 'insufficient_quota'}}).encode()
        with patch('core.services.study_notes.urlopen', side_effect=http_error(429, body)), \
                self.assertLogs('core.services.study_notes', 'WARNING') as logs:
            with self.assertRaises(StudyGenerationError):
                request_structured({'type': 'object'}, 'x', {'a': 1})
        self.assertIn('http_status=429 type=insufficient_quota', logs.output[0])
        self.assertIn('s; content omitted', logs.output[0])

    def test_cut_off_response_logs_the_reason(self):
        body = json.dumps({'status': 'incomplete', 'incomplete_details': {'reason': 'max_output_tokens'},
                           'usage': {'input_tokens': 10, 'output_tokens': 3600}}).encode()
        with patch('core.services.study_notes.urlopen', return_value=io.BytesIO(body)), \
                self.assertLogs('core.services.study_notes', 'INFO') as logs:
            with self.assertRaises(StudyGenerationError):
                request_structured({'type': 'object'}, 'x', {'a': 1})
        self.assertIn('Incomplete response: max_output_tokens', logs.output[-1])
