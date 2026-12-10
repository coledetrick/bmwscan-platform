import unittest
from datetime import datetime, timedelta, timezone

from bmwscan_platform.core.models import E39_MS43, RecordingSession, SignalSample
from bmwscan_platform.infrastructure.replay_backend import ReplayBackend


class ReplayBackendTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 9, tzinfo=timezone.utc)
        self.session = RecordingSession(profile_key="E39_MS43", started_at=self.start)
        self.session.add(SignalSample("DME.rpm", 700, self.start, "rpm"))
        self.session.add(SignalSample("DME.rpm", 750, self.start + timedelta(seconds=1), "rpm"))
        self.session.add(SignalSample("DME.coolant", 90, self.start + timedelta(seconds=1), "C"))
        self.session.close(self.start + timedelta(seconds=1))

    def test_replay_returns_values_observed_at_cursor(self):
        backend = ReplayBackend(self.session)
        self.assertEqual([(sample.signal_key, sample.value) for sample in backend.read([])], [("DME.rpm", 700)])
        backend.seek(self.start + timedelta(seconds=1))
        self.assertEqual([(sample.signal_key, sample.value) for sample in backend.read(["DME.rpm"])], [("DME.rpm", 750)])

    def test_discovery_and_timeline_are_deterministic(self):
        backend = ReplayBackend(self.session)
        definitions = list(backend.discover(E39_MS43))
        self.assertEqual([definition.key for definition in definitions], ["DME.coolant", "DME.rpm"])
        self.assertEqual(len(backend.timeline(["DME.rpm"])), 2)

    def test_naive_cursor_is_refused(self):
        backend = ReplayBackend(self.session)
        with self.assertRaises(ValueError):
            backend.seek(datetime(2026, 12, 9))
