import re
from pathlib import Path
from django.conf import settings
from django.test import SimpleTestCase


class PoFileTests(SimpleTestCase):
    """GNU msgfmt (run by compilemessages on Render) rejects a message defined
    twice, including an active entry that repeats an obsolete "#~" one."""

    def test_no_message_is_defined_twice(self):
        for po in sorted(Path(settings.BASE_DIR, 'locale').glob('*/LC_MESSAGES/django.po')):
            text = po.read_text(encoding='utf-8')
            # Single-line msgids are enough to catch the entries added by hand.
            # (context, msgid): the same text under different msgctxt is fine.
            active = re.findall(r'^(?:msgctxt "(.*)"\n)?msgid "(.+)"$', text, re.M)
            obsolete = re.findall(r'^(?:#~ msgctxt "(.*)"\n)?#~ msgid "(.+)"$', text, re.M)
            dupes = sorted({m for m in active if active.count(m) > 1} | (set(active) & set(obsolete)))
            self.assertEqual(dupes, [], po)
