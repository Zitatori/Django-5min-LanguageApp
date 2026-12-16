"""ICE servers for the lesson call.

A relay (TURN) is what lets people on strict office, school or mobile networks
connect at all. With Cloudflare configured, each page load gets its own
short-lived TURN credentials; the long-term key never reaches the browser.
Otherwise, or if Cloudflare cannot be reached, the free public relay is used.
"""
import json
import logging
import re
from urllib.request import Request, urlopen

from django.conf import settings

from core.services.openai_errors import describe_failure

logger = logging.getLogger(__name__)
_PORT_53 = re.compile(r':53(\?|$)')

CREDENTIAL_TTL_SECONDS = 4 * 60 * 60  # longer than any lesson, extensions included

FALLBACK_ICE_SERVERS = [
    {'urls': ['stun:stun.l.google.com:19302', 'stun:stun1.l.google.com:19302',
              'stun:stun2.l.google.com:19302', 'stun:stun3.l.google.com:19302']},
    {'urls': 'turn:openrelay.metered.ca:80', 'username': 'openrelayproject', 'credential': 'openrelayproject'},
    {'urls': 'turn:openrelay.metered.ca:443', 'username': 'openrelayproject', 'credential': 'openrelayproject'},
    {'urls': 'turn:openrelay.metered.ca:443?transport=tcp', 'username': 'openrelayproject', 'credential': 'openrelayproject'},
]


def _clean(servers):
    """Keep well-formed entries; drop port 53, which browsers block and only slows ICE down."""
    cleaned = []
    for server in servers:
        urls = server.get('urls')
        urls = [urls] if isinstance(urls, str) else urls
        if not isinstance(urls, list):
            raise ValueError('Invalid urls')
        urls = [u for u in urls if isinstance(u, str) and u.startswith(('stun:', 'turn:', 'turns:')) and not _PORT_53.search(u)]
        if not urls:
            continue
        entry = {'urls': urls}
        if any(u.startswith(('turn:', 'turns:')) for u in urls):
            if not isinstance(server.get('username'), str) or not isinstance(server.get('credential'), str):
                raise ValueError('TURN entry without credentials')
            entry.update(username=server['username'], credential=server['credential'])
        cleaned.append(entry)
    if not any('username' in e for e in cleaned):
        raise ValueError('No TURN server returned')
    return cleaned


def ice_servers(label=''):
    key_id, token = settings.CLOUDFLARE_TURN_KEY_ID.strip(), settings.CLOUDFLARE_TURN_API_TOKEN.strip()
    if not (key_id and token):
        return FALLBACK_ICE_SERVERS
    body = {'ttl': CREDENTIAL_TTL_SECONDS}
    if label:
        body['customIdentifier'] = label[:64]
    request = Request(
        f'https://rtc.live.cloudflare.com/v1/turn/keys/{key_id}/credentials/generate-ice-servers',
        data=json.dumps(body).encode(), method='POST',
        headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
    try:
        with urlopen(request, timeout=5) as response:
            servers = _clean(json.loads(response.read(50000))['iceServers'])
        return servers
    except Exception as exc:
        # Never log the key, the token or the returned credentials.
        logger.warning('cloudflare_turn failed (%s); using the public relay', describe_failure(exc))
        return FALLBACK_ICE_SERVERS
