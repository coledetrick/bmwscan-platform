import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from bmwscan_platform.application.recording import RecordingService
from bmwscan_platform.core.contracts import DiagnosticBackend
from bmwscan_platform.core.models import E46_MS45, SignalDefinition, SignalSample, Verification
from bmwscan_platform.infrastructure.sqlite_repository import SqliteSessionRepository


class FakeBackend(DiagnosticBackend):
    name = "fixture"

    def discover(self, profile):
        return [SignalDefinition("rpm", "Engine speed", "rpm", "engine", Verification.UNVERIFIED)]

    def read(self, signal_keys):
        return [SignalSample("rpm", 750, datetime.now(timezone.utc), "rpm", "fixture")]


class RecordingTests(unittest.TestCase):
    def test_recording_is_persisted_locally(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SqliteSessionRepository(Path(directory) / "sessions.db")
            session = RecordingService(FakeBackend(), repository).capture_once(E46_MS45, ["rpm"])
            self.assertEqual(len(session.samples), 1)
            saved = repository.list_sessions()
            self.assertEqual(saved[0]["id"], session.id)
            self.assertEqual(saved[0]["profile_key"], "E46_MS45")


if __name__ == "__main__":
    unittest.main()
