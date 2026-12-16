"""One log line per lesson call that connects or fails, to see where a failing call stops.

The browser sends only states and counts (no IP addresses, no media). Everything
is checked against short allow-lists here, so nothing free-form reaches the logs.
"""
import logging
import re

logger = logging.getLogger(__name__)

_WORD = re.compile(r'^[A-Za-z-]{1,30}$')
_STATES = {'new', 'checking', 'connecting', 'connected', 'completed', 'disconnected', 'failed', 'closed'}
_CANDIDATES = {'host', 'srflx', 'prflx', 'relay', 'unknown'}
_SIGNALS = {'join', 'offer', 'answer', 'ice-candidate', 'camera_state', 'extend_request', 'extend_declined'}


def _word(value, allowed=None):
    if not isinstance(value, str) or not _WORD.match(value):
        return '-'
    return value if allowed is None or value in allowed else 'other'


def _counts(value, allowed):
    if not isinstance(value, dict):
        return '-'
    parts = [f'{k}={min(int(v), 999)}' for k, v in sorted(value.items())
             if k in allowed and isinstance(v, int) and not isinstance(v, bool) and v > 0]
    return ','.join(parts) or '0'


def _states(value):
    if not isinstance(value, list):
        return '-'
    return '>'.join(_word(s, _STATES) for s in value[:12]) or '-'


def device_summary(user_agent):
    """Platform and browser only; in-app browsers are a common cause of failed calls."""
    ua = user_agent if isinstance(user_agent, str) else ''
    platform = next((name for key, name in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'),
                                             ('Windows', 'Windows'), ('Mac OS X', 'Mac'), ('CrOS', 'ChromeOS'),
                                             ('Linux', 'Linux')) if key in ua), 'other')
    browser = next((name for key, name in (('Line/', 'LINE-in-app'), ('Instagram', 'Instagram-in-app'),
                                            ('FBAN', 'Facebook-in-app'), ('FBAV', 'Facebook-in-app'),
                                            ('wv)', 'Android-webview'), ('Edg/', 'Edge'), ('OPR/', 'Opera'),
                                            ('Firefox/', 'Firefox'), ('FxiOS', 'Firefox'), ('CriOS', 'Chrome'),
                                            ('SamsungBrowser', 'Samsung'), ('Chrome/', 'Chrome'),
                                            ('Safari/', 'Safari')) if key in ua), 'other')
    return f'{platform}/{browser}'


def log_call_diagnostics(match_id, data):
    outcome = _word(data.get('outcome'), {'connected', 'failed'})
    pair = data.get('pair') if isinstance(data.get('pair'), dict) else {}
    seconds = data.get('seconds')
    reconnects = data.get('reconnects')
    line = (
        f'call_diag match={match_id} outcome={outcome} role={_word(data.get("role"), {"student", "tutor"})} '
        f'device={device_summary(data.get("ua"))} relay={_word(data.get("relay_configured"), {"cloudflare", "public", "unknown"})} '
        f'ws={_word(data.get("ws"), {"connecting", "open", "error", "closed"})} media={_word(data.get("media"))} '
        f'sent={_counts(data.get("sent"), _SIGNALS)} local={_counts(data.get("local"), _CANDIDATES)} '
        f'remote={_counts(data.get("remote"), _CANDIDATES)} ice={_states(data.get("ice"))} pc={_states(data.get("pc"))} '
        f'pair={_word(pair.get("local"), _CANDIDATES)}/{_word(pair.get("remote"), _CANDIDATES)}/'
        f'{_word(pair.get("protocol"), {"udp", "tcp"})}/{_word(pair.get("relay_protocol"), {"udp", "tcp", "tls"})} '
        f'seconds={min(seconds, 9999) if isinstance(seconds, int) and seconds >= 0 else "-"} '
        f'reconnects={min(reconnects, 99) if isinstance(reconnects, int) and reconnects >= 0 else "-"}'
    )
    (logger.warning if outcome == 'failed' else logger.info)(line)
    return line
