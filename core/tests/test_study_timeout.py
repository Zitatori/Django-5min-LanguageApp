from django.conf import settings
from django.test import SimpleTestCase


class StudyTimeoutTests(SimpleTestCase):
    def test_long_notes_have_time_to_finish_within_the_hosting_limit(self):
        # Measured: two full French lessons took 24-31 seconds. Render cuts requests at 100.
        self.assertGreaterEqual(settings.OPENAI_STUDY_TIMEOUT_SECONDS, 60)
        self.assertLess(settings.OPENAI_STUDY_TIMEOUT_SECONDS, 100)
