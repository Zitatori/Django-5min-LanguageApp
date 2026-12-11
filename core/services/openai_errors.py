"""Describe a failed OpenAI request for the logs, without content or credentials.

Only the HTTP status and OpenAI's own error type and code are kept (for example
"http_status=429 type=insufficient_quota code=insufficient_quota"), so a
running-out-of-credit failure can be told apart from a bad key or a timeout.
"""
import json
import re
import socket
from urllib.error import HTTPError, URLError

_SAFE = re.compile(r'^[A-Za-z0-9_.-]{1,60}$')
_DETAIL = re.compile(r'^[A-Za-z0-9 _.:,()-]{1,80}$')


def _safe(value):
    return value if isinstance(value, str) and _SAFE.match(value) else '-'


def describe_failure(exc):
    if isinstance(exc, HTTPError):
        kind = code = '-'
        try:
            error = json.loads(exc.read(4000) or b'{}').get('error') or {}
            kind, code = _safe(error.get('type')), _safe(error.get('code'))
        except Exception:
            pass
        return f'http_status={exc.code} type={kind} code={code}'
    if isinstance(exc, (TimeoutError, socket.timeout)) or (
            isinstance(exc, URLError) and isinstance(exc.reason, (TimeoutError, socket.timeout))):
        return 'timeout'
    if isinstance(exc, (URLError, OSError)):
        return 'network_error'
    # Our own validation messages are fixed text ('Missing quiz reading'); anything
    # that could echo model output is reduced to the exception's class name.
    detail = str(exc)
    if not _DETAIL.match(detail):
        detail = '-'
    return f'invalid_response ({type(exc).__name__}: {detail})'
